"""OpenStudio v3.5.1 regression tests for full-bleed AST, telemetry, frameless SVG, and deferral."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
from PIL import Image

import openstudio
from openstudio import (
    GLOBAL_TELEMETRY,
    GOLDEN_API,
    Canvas,
    Style,
    render_batch,
    tag_schema_summary,
    telemetry_summary,
)
from openstudio.canvas.html_tags import expand_os_tags
from openstudio.illustrations.library import render_illustration_svg


def test_full_bleed_html_block_passes_auto_fix_and_render_batch(tmp_path: Path) -> None:
    """Full-bleed 1080x1350 HtmlBlock must not trigger OS-E001 false positives under auto_fix."""
    st = Style.get("MidnightPro")
    c = Canvas(1080, 1350, background=st.palette.bg_primary, id="full_bleed_poster")
    c.add_html_block(
        '<div class="w-full h-full flex flex-col justify-between p-12 bg-primary">'
        '<h1 class="font-heading text-4xl text-primary">Full Bleed Art</h1>'
        '<p class="text-secondary">Valid full-bleed layout inside safe margins.</p>'
        "</div>",
        width=1080,
        height=1350,
        style=st,
        id="main_html",
    )

    report = render_batch({"01_full_bleed_poster": c}, out_dir=tmp_path, auto_fix=True)
    assert len(report.items) == 1
    item = report.items[0]
    assert item.fix_log is not None
    assert item.fix_log["passed"] is True
    assert item.fix_log["remaining_error_count"] == 0
    assert item.fix_log["rolled_back_count"] == 0
    assert item.error_count == 0
    # No double-prefixing of already-numbered label
    assert item.output_path.name == "01_full_bleed_poster.png"
    assert item.output_path.is_file()


def test_top_level_exports_and_sdk_telemetry_hooks(tmp_path: Path) -> None:
    """Top-level exports work, GOLDEN_API stays <= 20, and direct SDK calls update telemetry."""
    assert len(GOLDEN_API) <= 20
    assert openstudio.tag_schema_summary is tag_schema_summary
    assert openstudio.GLOBAL_TELEMETRY is GLOBAL_TELEMETRY
    assert openstudio.telemetry_summary is telemetry_summary
    assert openstudio.render_batch is render_batch

    schema = tag_schema_summary()
    assert "os-illustration" in schema["tags"]
    assert "frame" in schema["tags"]["os-illustration"]["attributes"]

    before = telemetry_summary()
    c = Canvas(600, 400, background="#0B1120", id="telemetry_sdk_test")
    c.add_html_block(
        '<div class="w-full h-full p-6 bg-primary text-primary">'
        '<os-icon name="totally_unknown_icon_xyz" size="20" />'
        "<p>SDK telemetry hook check</p></div>",
        width=600,
        height=400,
        style="MidnightPro",
        id="main_html",
    )
    # Trigger a real auto_fix repair on a low-contrast native text layer in clear dark area
    c.add_text("Low contrast", x=40, y=260, font_size=24, color="#101828", id="low_c")
    render_batch({"sdk_telemetry_item": c}, out_dir=tmp_path, auto_fix=True)
    after = telemetry_summary()

    assert after["render_ms_total"] > before["render_ms_total"]
    assert after["unknown_icon_warnings"] >= before["unknown_icon_warnings"] + 1
    assert after["autofix_repairs"] >= before["autofix_repairs"] + 1
    assert (after["cache_hits"] + after["cache_misses"]) >= (
        before["cache_hits"] + before["cache_misses"]
    )


def test_os_illustration_defaults_to_frameless_and_supports_card_frame() -> None:
    """<os-illustration> defaults to frame='none' (no outer rect) and supports frame='card'."""
    st = Style.get("WarmStudio")
    frameless_bot = render_illustration_svg("botanical_still_life", width=400, height=320, style=st)
    assert frameless_bot is not None
    assert "<rect " not in frameless_bot

    frameless_arch = render_illustration_svg(
        "editorial_architecture", width=400, height=320, style=st
    )
    assert frameless_arch is not None
    assert 'data-os-illustration-frame="card"' not in frameless_arch

    card_bot = render_illustration_svg(
        "botanical_still_life", width=400, height=320, style=st, frame="card"
    )
    assert card_bot is not None
    assert 'data-os-illustration-frame="card"' in card_bot

    expanded_default = expand_os_tags(
        '<os-illustration kind="botanical_still_life" width="320" height="260" />',
        style=st,
    )
    assert "<svg" in expanded_default
    assert "<rect " not in expanded_default

    expanded_card = expand_os_tags(
        '<os-illustration kind="botanical_still_life" width="320" height="260" frame="card" />',
        style=st,
    )
    assert 'data-os-illustration-frame="card"' in expanded_card


def test_render_batch_filename_prefix_and_deferred_10_canvas_build(tmp_path: Path) -> None:
    """render_batch avoids double prefixes and deferred HtmlBlock keeps 10-canvas build fast."""
    colors = [
        "#E11D48",
        "#F97316",
        "#EAB308",
        "#22C55E",
        "#14B8A6",
        "#0EA5E9",
        "#3B82F6",
        "#6366F1",
        "#A855F7",
        "#EC4899",
    ]
    t0 = time.perf_counter()
    canvases: dict[str, Canvas] = {}
    for idx, col in enumerate(colors, 1):
        key = f"{idx:02d}_op_art_moire"
        cv = Canvas(320, 240, background="#0B1120", id=key)
        cv.add_html_block(
            f'<div style="width:100%;height:100%;background:{col};display:flex;'
            f'align-items:center;justify-content:center;color:#FFFFFF;font-size:24px;">'
            f"Plate {idx:02d}</div>",
            width=320,
            height=240,
            style="MidnightPro",
            id="main_html",
        )
        # Deferred: must still be pending before render_batch()
        assert "main_html" in cv._deferred_html_blocks
        canvases[key] = cv
    build_ms = (time.perf_counter() - t0) * 1000.0
    # 10 canvases built with deferred HtmlBlock should take well under 500ms (no Chromium yet)
    assert build_ms < 500.0, f"Deferred 10-canvas build took too long: {build_ms:.1f}ms"

    report = render_batch(canvases, out_dir=tmp_path)
    assert len(report.items) == 10
    means: list[tuple[float, float, float]] = []
    for idx, item in enumerate(report.items, 1):
        assert item.output_path.name == f"{idx:02d}_op_art_moire.png"
        assert item.output_path.is_file()
        with Image.open(item.output_path) as im:
            arr = np.asarray(im.convert("RGB"), dtype=np.float32)
            means.append(
                (float(arr[:, :, 0].mean()), float(arr[:, :, 1].mean()), float(arr[:, :, 2].mean()))
            )
    # Ensure all 10 rendered canvases are visually distinct (strict cache isolation)
    assert len({tuple(round(v, 0) for v in m) for m in means}) == 10

    # Verify prefix_index=True skips already-numbered keys and prefixes unnumbered ones
    rep_prefixed = render_batch(
        {"01_numbered": canvases["01_op_art_moire"], "unnumbered": canvases["02_op_art_moire"]},
        out_dir=tmp_path / "prefixed",
        prefix_index=True,
    )
    names = [it.output_path.name for it in rep_prefixed.items]
    assert names == ["01_numbered.png", "02_unnumbered.png"]
