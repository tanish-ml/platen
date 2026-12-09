"""Golden Recipe 04: 2-second 30fps animated teaser GIF + hero keyframe PDF summary."""

from __future__ import annotations

from pathlib import Path

from openstudio import (
    Anchor,
    AudioCue,
    BrandTheme,
    Canvas,
    Caption,
    Document,
    Easing,
    FontStyle,
    Keyframe,
    LinearGradient,
    Timeline,
    Transition,
)


def _make_scene_canvas(title: str, subtitle: str, accent: str, cid: str) -> Canvas:
    """Build a crisp 640x360 scene Canvas for motion sequencing."""
    canvas = Canvas(
        width=640,
        height=360,
        background=LinearGradient("#0B1120", "#1E293B", angle=135.0),
        id=cid,
    )
    with canvas.transaction("compose_scene", validate_bounds=True, forbid_text_overlap=True):
        bar = canvas.add_shape(
            "rect", width=12, height=180, fill=accent, corner_radius=6.0, id="bar"
        )
        canvas.align_to(bar.id, anchor=Anchor.CENTER_LEFT, margin=48.0)

        h1 = canvas.add_text(
            title,
            font_style=FontStyle.BOLD,
            font_size=38,
            color="#F8FAFC",
            max_width=480.0,
            id="title",
        )
        canvas.place_right_of(h1.id, bar.id, gap=24.0, align="top")

        sub = canvas.add_text(
            subtitle,
            font_size=20,
            color="#CBD5E1",
            max_width=480.0,
            id="sub",
        )
        canvas.place_below(sub.id, h1.id, gap=14.0, align="left")
    return canvas


def build_animated_launch_teaser(
    gif_path: str | Path = "workspace/04_animated_launch_teaser.gif",
    pdf_path: str | Path = "workspace/04_launch_teaser_summary.pdf",
) -> tuple[Path, Path]:
    """Build a 2-second 30fps animated teaser GIF and embed its hero frame into a PDF.

    Parameters
    ----------
    gif_path : str or Path, default="workspace/04_animated_launch_teaser.gif"
        Output path for the animated GIF.
    pdf_path : str or Path, default="workspace/04_launch_teaser_summary.pdf"
        Output path for the hero-frame PDF summary.

    Returns
    -------
    tuple[Path, Path]
        ``(written_gif_path, written_pdf_path)``.
    """
    scene_1 = _make_scene_canvas(
        "OpenStudio 2.0",
        "Code-First Canvas, Document & Motion Suite",
        "#38BDF8",
        "teaser_scene_1",
    )
    scene_2 = _make_scene_canvas(
        "Zero-Copy Pipeline",
        "Canvas -> Timeline -> Vector PDF in Memory",
        "#22C55E",
        "teaser_scene_2",
    )

    timeline = Timeline(
        width=640,
        height=360,
        fps=30,
        theme=BrandTheme.resolve("midnight_pro"),
        id="launch_teaser",
    )
    with timeline.transaction("sequence_teaser", validate_overlaps=True, validate_sync=True):
        timeline.add_track("main")
        timeline.add_clip(
            "main",
            scene_1,
            start=0.0,
            duration=1.0,
            opacity=[
                Keyframe(0.0, 0.0, Easing.LINEAR),
                Keyframe(0.25, 1.0, Easing.EASE_OUT),
                Keyframe(1.0, 1.0, Easing.LINEAR),
            ],
            id="intro_clip",
        )
        timeline.add_clip(
            "main",
            scene_2,
            start=1.0,
            duration=1.0,
            transition_in=Transition("slide_left", duration=0.35),
            id="outro_clip",
        )
        timeline.camera.add_keyframe(0.0, zoom=1.0, x=0.0, y=0.0, easing="ease_in_out")
        timeline.camera.add_keyframe(2.0, zoom=1.12, x=14.0, y=-6.0)
        timeline.add_captions(
            [
                Caption(0.1, 0.95, "OpenStudio Code-First Suite", highlight_word="Code-First"),
                Caption(1.05, 1.95, "Zero-Copy Motion & PDF Export", highlight_word="Motion"),
            ],
            style="pill_dark",
        )
        timeline.add_audio_cue(
            AudioCue(id="bed_track", start=0.0, duration=1.95, label="music_bed")
        )

    timeline.assert_no_track_overlaps()
    timeline.assert_duration_bounds(max_seconds=2.5)
    timeline.assert_audio_video_sync(tolerance=0.05)
    written_gif = timeline.export_gif(gif_path)
    timeline.export_mp4(Path(gif_path).with_suffix(".mp4"), crf=23, preset="ultrafast")
    timeline.export_srt(Path(gif_path).with_suffix(".srt"))

    # 3-Way Cross-App: Embed hero keyframe at t=1.5s directly into a PDF summary (zero temp files).
    summary = Document(size="16:9", margins=44.0, title="Animated Teaser Summary", id="teaser_pdf")
    with summary.transaction("embed_hero_frame"):
        summary.add_heading("OpenStudio 3-Way Pipeline: Canvas -> Timeline -> Document", level=1)
        summary.add_paragraph(
            "The frame below was sampled directly in memory from Timeline.frame_as_canvas(1.5) "
            "and embedded into this vector PDF without writing any temporary image files."
        )
        summary.add_canvas_embed(
            timeline.frame_as_canvas(1.5),
            width=480.0,
            caption="Hero Keyframe sampled at t = 1.50s (30 fps sequence)",
        )
    written_pdf = summary.export_pdf(pdf_path)
    return written_gif, written_pdf


if __name__ == "__main__":
    gif_out, pdf_out = build_animated_launch_teaser()
    print(f"Exported animated teaser -> {gif_out} and summary -> {pdf_out}")
