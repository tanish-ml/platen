"""Unit tests for unified 2D geometry, 9-point anchors, padding, errors, and font resolution."""

from __future__ import annotations

import pytest
from PIL import ImageFont
from reportlab.pdfbase import pdfmetrics

from openstudio import Anchor, FontRegistry, FontStyle, Padding, Rect
from openstudio.core.errors import (
    ContrastError,
    InvalidTransactionError,
    LayerNotFoundError,
    LayerOverlapError,
    LayoutOverflowError,
    OpenStudioError,
    SpatialBoundsError,
)
from openstudio.core.geometry import (
    align_rect,
    place_rect_above,
    place_rect_below,
    place_rect_left_of,
    place_rect_right_of,
)


def test_core_geometry_public_symbols() -> None:
    """Verify public geometry and font symbols expose expected attributes."""
    rect = Rect(x=10.0, y=20.0, width=100.0, height=50.0)
    padding = Padding(top=8.0, right=8.0, bottom=8.0, left=8.0)
    assert rect.width == 100.0
    assert padding.top == 8.0
    assert Anchor.CENTER.value == "center"
    assert FontStyle.BOLD.value == "bold"
    assert callable(FontRegistry.resolve_ttf_path)


def test_rect_properties() -> None:
    """Verify edges, centers, and area."""
    r = Rect(10, 20, 100, 50)
    assert (r.left, r.right, r.top, r.bottom) == (10, 110, 20, 70)
    assert (r.center_x, r.center_y) == (60, 45)
    assert r.center == (60, 45)
    assert r.area == 5000


def test_rect_negative_coordinates_allowed() -> None:
    """Negative origin is valid."""
    r = Rect(-30, -40, 10, 20)
    assert r.right == -20
    assert r.bottom == -20


@pytest.mark.parametrize(("w", "h"), [(-1, 5), (5, -1)])
def test_rect_negative_dimensions_rejected(w: float, h: float) -> None:
    """Negative dimensions raise ValueError."""
    with pytest.raises(ValueError, match="non-negative"):
        Rect(0, 0, w, h)


def test_rect_zero_size_allowed() -> None:
    """Zero-size rectangles are valid."""
    assert Rect(1, 2, 0, 0).area == 0


def test_contains() -> None:
    """Containment includes edge-sharing and rejects overflow."""
    outer = Rect(0, 0, 100, 100)
    assert outer.contains(Rect(10, 10, 20, 20))
    assert outer.contains(Rect(0, 0, 100, 100))
    assert not outer.contains(Rect(90, 90, 20, 20))
    assert outer.contains(Rect(-0.0000001, 0, 100, 100))


def test_intersects_overlap() -> None:
    """Overlapping rectangles intersect."""
    assert Rect(0, 0, 10, 10).intersects(Rect(5, 5, 10, 10))


def test_intersects_edge_touching_false() -> None:
    """Edge-touching rectangles do not count as overlapping."""
    a = Rect(0, 0, 10, 10)
    assert not a.intersects(Rect(10, 0, 10, 10))
    assert not a.intersects(Rect(0, 10, 10, 10))
    assert not a.intersects(Rect(10, 10, 10, 10))


def test_intersects_disjoint_false() -> None:
    """Disjoint rectangles do not intersect."""
    assert not Rect(0, 0, 10, 10).intersects(Rect(50, 50, 5, 5))


def test_intersection_rect() -> None:
    """Intersection returns exact overlapping rect."""
    got = Rect(0, 0, 10, 10).intersection(Rect(5, 6, 10, 10))
    assert got == Rect(5, 6, 5, 4)


def test_intersection_none_for_touching_and_disjoint() -> None:
    """Touching and disjoint rectangles have no intersection."""
    a = Rect(0, 0, 10, 10)
    assert a.intersection(Rect(10, 0, 5, 5)) is None
    assert a.intersection(Rect(20, 20, 5, 5)) is None


def test_inset_scalar_and_padding() -> None:
    """Inset supports scalars and Padding."""
    r = Rect(0, 0, 100, 60)
    assert r.inset(10) == Rect(10, 10, 80, 40)
    assert r.inset(Padding(1, 2, 3, 4)) == Rect(4, 1, 94, 56)


def test_inset_clamps_to_zero() -> None:
    """Over-inset clamps dimensions to zero."""
    got = Rect(0, 0, 10, 10).inset(20)
    assert got.width == 0.0
    assert got.height == 0.0


def test_outset() -> None:
    """Outset grows the rectangle."""
    assert Rect(10, 10, 20, 20).outset(5) == Rect(5, 5, 30, 30)
    assert Rect(10, 10, 20, 20).outset(Padding(1, 2, 3, 4)) == Rect(6, 9, 26, 24)


def test_translate_with_position_with_size() -> None:
    """Translate and replace helpers return new rects."""
    r = Rect(1, 2, 3, 4)
    assert r.translate(10, -2) == Rect(11, 0, 3, 4)
    assert r.with_position(0, 0) == Rect(0, 0, 3, 4)
    assert r.with_size(9, 8) == Rect(1, 2, 9, 8)


def test_overflow_deltas() -> None:
    """Overflow is reported per edge and zero when inside."""
    bounds = Rect(0, 0, 100, 100)
    assert Rect(10, 10, 20, 20).overflow_deltas(bounds) == {
        "left": 0.0,
        "top": 0.0,
        "right": 0.0,
        "bottom": 0.0,
    }
    assert Rect(-5, -6, 120, 130).overflow_deltas(bounds) == {
        "left": 5.0,
        "top": 6.0,
        "right": 15.0,
        "bottom": 24.0,
    }


def test_to_dict_rect_padding() -> None:
    """Serialization helpers."""
    assert Rect(1, 2, 3, 4).to_dict() == {"x": 1, "y": 2, "width": 3, "height": 4}
    assert Padding(1, 2, 3, 4).to_dict() == {"top": 1, "right": 2, "bottom": 3, "left": 4}


def test_padding_constructors() -> None:
    """Padding factories."""
    assert Padding.uniform(5) == Padding(5, 5, 5, 5)
    assert Padding.symmetric(vertical=1, horizontal=2) == Padding(1, 2, 1, 2)
    assert Padding.symmetric() == Padding(0, 0, 0, 0)
    p = Padding(1, 2, 3, 4)
    assert Padding.from_value(p) is p
    assert Padding.from_value(7) == Padding.uniform(7)
    assert p.horizontal == 6
    assert p.vertical == 4


def test_anchor_points_all_nine() -> None:
    """Anchor points resolve for all nine anchors and plain strings."""
    r = Rect(10, 20, 100, 40)
    expected = {
        Anchor.TOP_LEFT: (10, 20),
        Anchor.TOP_CENTER: (60, 20),
        Anchor.TOP_RIGHT: (110, 20),
        Anchor.CENTER_LEFT: (10, 40),
        Anchor.CENTER: (60, 40),
        Anchor.CENTER_RIGHT: (110, 40),
        Anchor.BOTTOM_LEFT: (10, 60),
        Anchor.BOTTOM_CENTER: (60, 60),
        Anchor.BOTTOM_RIGHT: (110, 60),
    }
    for anchor, point in expected.items():
        assert r.anchor_point(anchor) == point
        assert r.anchor_point(anchor.value) == point


def test_anchor_point_invalid() -> None:
    """Unknown anchors raise ValueError."""
    with pytest.raises(ValueError, match="Unknown anchor"):
        Rect(0, 0, 1, 1).anchor_point("middle")


@pytest.mark.parametrize("anchor", list(Anchor))
def test_align_rect_all_anchors_match_closed_form(anchor: Anchor) -> None:
    """align_rect satisfies x' = Tx + ax(Tw-Sw) + (1-2ax)m + dx."""
    target = Rect(0, 0, 1000, 600)
    subject = Rect(0, 0, 100, 50)
    margin, dx, dy = 20.0, 3.0, -4.0
    ax = {"left": 0.0, "center": 0.5, "right": 1.0}[
        "left" if "left" in anchor.value else "right" if "right" in anchor.value else "center"
    ]
    ay = {"top": 0.0, "center": 0.5, "bottom": 1.0}[
        "top" if "top" in anchor.value else "bottom" if "bottom" in anchor.value else "center"
    ]
    got = align_rect(subject, target, anchor, offset_x=dx, offset_y=dy, margin=margin)
    assert got.x == pytest.approx(0 + ax * (1000 - 100) + (1 - 2 * ax) * margin + dx)
    assert got.y == pytest.approx(0 + ay * (600 - 50) + (1 - 2 * ay) * margin + dy)
    assert (got.width, got.height) == (100, 50)


def test_align_rect_default_center_and_string_anchor() -> None:
    """Default anchor centers; strings accepted."""
    got = align_rect(Rect(5, 5, 100, 50), Rect(0, 0, 200, 100))
    assert got == Rect(50, 25, 100, 50)
    assert align_rect(Rect(0, 0, 10, 10), Rect(0, 0, 100, 100), "bottom_right") == Rect(
        90, 90, 10, 10
    )


def test_place_below_alignments() -> None:
    """place_rect_below across cross-axis alignments."""
    ref = Rect(100, 100, 200, 50)
    s = Rect(0, 0, 100, 20)
    assert place_rect_below(s, ref, gap=10) == Rect(100, 160, 100, 20)
    assert place_rect_below(s, ref, gap=10, align="center") == Rect(150, 160, 100, 20)
    assert place_rect_below(s, ref, gap=10, align="right") == Rect(200, 160, 100, 20)
    assert place_rect_below(s, ref).y == 166


def test_place_above_alignments() -> None:
    """place_rect_above across cross-axis alignments."""
    ref = Rect(100, 100, 200, 50)
    s = Rect(0, 0, 100, 20)
    assert place_rect_above(s, ref, gap=10) == Rect(100, 70, 100, 20)
    assert place_rect_above(s, ref, gap=10, align="center") == Rect(150, 70, 100, 20)
    assert place_rect_above(s, ref, gap=10, align="right") == Rect(200, 70, 100, 20)


def test_place_right_of_alignments() -> None:
    """place_rect_right_of across cross-axis alignments."""
    ref = Rect(100, 100, 200, 50)
    s = Rect(0, 0, 40, 20)
    assert place_rect_right_of(s, ref, gap=8) == Rect(308, 100, 40, 20)
    assert place_rect_right_of(s, ref, gap=8, align="center") == Rect(308, 115, 40, 20)
    assert place_rect_right_of(s, ref, gap=8, align="bottom") == Rect(308, 130, 40, 20)


def test_place_left_of_alignments() -> None:
    """place_rect_left_of across cross-axis alignments."""
    ref = Rect(100, 100, 200, 50)
    s = Rect(0, 0, 40, 20)
    assert place_rect_left_of(s, ref, gap=8) == Rect(52, 100, 40, 20)
    assert place_rect_left_of(s, ref, gap=8, align="center") == Rect(52, 115, 40, 20)
    assert place_rect_left_of(s, ref, gap=8, align="bottom") == Rect(52, 130, 40, 20)


def test_place_invalid_align() -> None:
    """Invalid cross-axis alignment raises ValueError."""
    with pytest.raises(ValueError, match="align"):
        place_rect_below(Rect(0, 0, 1, 1), Rect(0, 0, 1, 1), align="top")
    with pytest.raises(ValueError, match="align"):
        place_rect_right_of(Rect(0, 0, 1, 1), Rect(0, 0, 1, 1), align="left")


def test_placed_rects_do_not_overlap() -> None:
    """Placement with gap yields non-intersecting rectangles."""
    ref = Rect(0, 0, 100, 100)
    s = Rect(0, 0, 30, 30)
    for placed in (
        place_rect_below(s, ref, gap=0),
        place_rect_above(s, ref, gap=0),
        place_rect_right_of(s, ref, gap=0),
        place_rect_left_of(s, ref, gap=0),
    ):
        assert not ref.intersects(placed)


@pytest.mark.parametrize(
    ("cls", "code"),
    [
        (SpatialBoundsError, "OS-E001"),
        (LayerOverlapError, "OS-E002"),
        (ContrastError, "OS-E003"),
        (LayerNotFoundError, "OS-E004"),
        (LayoutOverflowError, "OS-E101"),
        (InvalidTransactionError, "OS-E201"),
    ],
)
def test_error_subclasses(cls: type[OpenStudioError], code: str) -> None:
    """Subclasses carry codes, remediation alias, details, str, and to_dict."""
    err = cls("boom", suggestion="fix it", details={"k": 1})  # type: ignore[call-arg]
    assert err.code == code
    assert err.message == "boom"
    assert err.remediation == "fix it"
    assert err.suggestion == "fix it"
    assert str(err) == f"[{code}] [{err.slug}] {cls.__name__}: boom\n  Remediation: fix it"
    assert err.to_dict() == {
        "error_type": cls.__name__,
        "code": code,
        "slug": err.slug,
        "message": "boom",
        "remediation": "fix it",
        "details": {"k": 1},
    }
    assert isinstance(err, OpenStudioError)


def test_base_error_defaults() -> None:
    """Base error defaults and no-remediation string."""
    err = OpenStudioError("plain")
    assert err.code == "OS-E000"
    assert err.details == {}
    assert err.remediation is None
    assert str(err) == "[OS-E000] [OpenStudioError] OpenStudioError: plain"
    assert err.to_dict()["remediation"] is None
    assert OpenStudioError("x", remediation="r", suggestion="s").remediation == "r"


@pytest.mark.parametrize("style", list(FontStyle))
@pytest.mark.parametrize("family", ["sans", "serif", "mono"])
def test_font_ttf_exists(family: str, style: FontStyle) -> None:
    """Every family/style resolves to an existing .ttf."""
    path = FontRegistry.resolve_ttf_path(family, style)
    assert path.is_file()
    assert path.suffix == ".ttf"
    assert FontRegistry.resolve_ttf_path(family, style.value) == path


def test_font_explicit_path_and_unknown() -> None:
    """Explicit .ttf paths work; unknown families fail."""
    path = FontRegistry.resolve_ttf_path("sans", FontStyle.BOLD)
    assert FontRegistry.resolve_ttf_path(str(path)) == path
    with pytest.raises(ValueError, match="Unknown font family"):
        FontRegistry.resolve_ttf_path("comic-nope")


def test_pil_and_reportlab_parity() -> None:
    """Pillow and ReportLab use the same binary and agree on widths."""
    font = FontRegistry.get_pil_font("sans", FontStyle.REGULAR, 100)
    assert isinstance(font, ImageFont.FreeTypeFont)
    assert FontRegistry.get_pil_font("sans", FontStyle.REGULAR, 100) is font
    name = FontRegistry.resolve_reportlab_name("sans", FontStyle.REGULAR)
    assert FontRegistry.resolve_reportlab_name("sans", FontStyle.REGULAR) == name
    assert name in pdfmetrics.getRegisteredFontNames()
    text = "OpenStudio"
    pil_w = font.getlength(text)
    rl_w = pdfmetrics.stringWidth(text, name, 100)
    assert abs(pil_w - rl_w) / rl_w < 0.02
    assert FontRegistry.measure_text(text, font_size=100) == (rl_w, 100.0)


def test_measure_text_scales_with_size() -> None:
    """Width scales linearly with size."""
    w1, _ = FontRegistry.measure_text("Hello", font_size=10)
    w2, h2 = FontRegistry.measure_text("Hello", font_size=20)
    assert w2 == pytest.approx(2 * w1)
    assert h2 == 20


def test_wrap_single_line_no_max_width() -> None:
    """Without max_width, only explicit newlines split."""
    lines, width, height = FontRegistry.wrap_and_measure_text("a b c\n\nd", font_size=10)
    assert lines == ["a b c", "", "d"]
    assert width == FontRegistry.measure_text("a b c", font_size=10)[0]
    assert height == pytest.approx(3 * 10 * 1.25)


def test_wrap_greedy_words() -> None:
    """Greedy wrap respects max_width."""
    text = "the quick brown fox jumps over the lazy dog"
    max_w = 100.0
    lines, width, height = FontRegistry.wrap_and_measure_text(
        text, font_size=12, max_width=max_w, line_height=1.5
    )
    assert len(lines) > 1
    assert " ".join(lines) == text
    assert width <= max_w
    assert height == pytest.approx(len(lines) * 12 * 1.5)


def test_wrap_long_unbroken_word() -> None:
    """Oversized tokens split at character level."""
    word = "W" * 60
    lines, width, _ = FontRegistry.wrap_and_measure_text(word, font_size=12, max_width=50.0)
    assert len(lines) > 1
    assert "".join(lines) == word
    assert width <= 50.0


def test_wrap_multiline_and_empty() -> None:
    """Explicit breaks and empty text are handled."""
    lines, _, _ = FontRegistry.wrap_and_measure_text("one\ntwo", font_size=12, max_width=500)
    assert lines == ["one", "two"]
    lines, width, height = FontRegistry.wrap_and_measure_text("", font_size=12, max_width=100)
    assert lines == [""]
    assert width == 0.0
    assert height == pytest.approx(15.0)


def test_phase20_render_cache_and_custom_font_registration(tmp_path: object) -> None:
    """Verify RenderCache LRU eviction/stats and FontRegistry custom TTF + glyph coverage."""
    import shutil
    from pathlib import Path

    from openstudio import RenderCache

    cache = RenderCache(max_entries=2, max_bytes=10_000)
    assert cache.get("missing") is None
    cache.put("a", "val_a", nbytes=100)
    cache.put("b", "val_b", nbytes=100)
    assert cache.get("a") == "val_a"  # promotes 'a' to MRU
    cache.put("c", "val_c", nbytes=100)  # evicts 'b'
    assert cache.get("b") is None
    stats = cache.stats()
    assert stats["hits"] == 1
    assert stats["misses"] == 2
    assert stats["evictions"] == 1

    # Register a custom .ttf font copy in a temporary directory and verify resolution.
    vera_src = FontRegistry.resolve_ttf_path("sans", FontStyle.REGULAR)
    font_dir = Path(str(tmp_path)) / "custom_fonts"
    font_dir.mkdir(parents=True, exist_ok=True)
    custom_ttf = font_dir / "BrandDisplay-Bold.ttf"
    shutil.copy2(vera_src, custom_ttf)

    families = FontRegistry.register_font_dir(font_dir)
    assert "branddisplay" in families
    resolved = FontRegistry.resolve_ttf_path("branddisplay", FontStyle.BOLD)
    assert resolved == custom_ttf.resolve()

    # Check glyph coverage: Latin text covered, CJK/Emoji missing in Bitstream Vera.
    assert FontRegistry.check_glyph_coverage("OpenStudio 2026!", family="sans") == []
    missing = FontRegistry.check_glyph_coverage("Hello 世界 🚀", family="sans")
    assert "世" in missing
    assert "🚀" in missing
