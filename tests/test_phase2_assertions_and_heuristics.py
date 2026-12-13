"""Phase 2 tests: OS-E001..OS-E008 slugs, per-line alignment, stroke contrast, and heuristics."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from openstudio import (
    Anchor,
    Canvas,
    CanvasOcclusionError,
    ContrastError,
    FontStyle,
    InvalidAssetError,
    SparseLayoutError,
    VectorPath,
)


def test_error_codes_and_readable_slugs() -> None:
    """Verify V1 codes are preserved alongside plain-English slugs for OS-E001..OS-E008."""
    occ = CanvasOcclusionError("cover")
    assert occ.code == "OS-E006"
    assert occ.slug == "CanvasOcclusion"
    assert "[OS-E006] [CanvasOcclusion]" in str(occ)

    sparse = SparseLayoutError("empty")
    assert sparse.code == "OS-E007"
    assert sparse.slug == "SparseLayout"
    assert "[OS-E007] [SparseLayout]" in str(sparse)

    asset = InvalidAssetError("bad.png")
    assert asset.code == "OS-E008"
    assert asset.slug == "InvalidAsset"
    assert "[OS-E008] [InvalidAsset]" in str(asset)


def test_per_line_text_align_center_and_right_within_max_width() -> None:
    """Verify wrapped lines center and right-align inside max_width (not tight bbox)."""
    canvas = Canvas(width=600, height=300, background="#0F172A")
    with canvas.transaction("aligned_text"):
        centered = canvas.add_text(
            "OPENSTUDIO\nAI",
            x=100,
            y=40,
            font_style=FontStyle.BOLD,
            font_size=36,
            color="#FFFFFF",
            max_width=400.0,
            text_align="center",
            id="centered",
        )
        assert centered.width == pytest.approx(400.0)

        right = canvas.add_text(
            "HI",
            x=100,
            y=180,
            font_style=FontStyle.BOLD,
            font_size=36,
            color="#FFFFFF",
            max_width=400.0,
            text_align="right",
            id="right_txt",
        )
        assert right.width == pytest.approx(400.0)

    arr = canvas.render_array()
    # Second line ("AI") of `centered` (around y=90..135) must have ink centered near x=300.
    line2 = arr[85:135, 100:500, 0] > 200
    xs_center = np.nonzero(line2)[1] + 100
    assert abs(float(xs_center.mean()) - 300.0) < 20.0

    # Right-aligned "HI" (y=180..230) must sit near the right edge x=500.
    r_line = arr[180:230, 100:500, 0] > 200
    xs_right = np.nonzero(r_line)[1] + 100
    assert float(xs_right.mean()) > 440.0


def test_stroke_contrast_os_e003_and_sparse_layout_os_e007() -> None:
    """Verify OS-E003 stroke contrast check and OS-E007 strict_layout dead-space guard."""
    c = Canvas(width=600, height=400, background="#0F172A")
    with c.transaction("low_contrast_stroke"):
        c.add_vector_path(
            VectorPath().move_to(50, 200).line_to(550, 200),
            stroke="#162033",
            stroke_width=4.0,
            id="dim_line",
        )
    with pytest.raises(ContrastError) as exc_info:
        c.assert_stroke_contrast("dim_line", min_ratio=3.0)
    assert exc_info.value.code == "OS-E003"
    assert "[LowContrast]" in str(exc_info.value)

    with c.transaction("fix_stroke"):
        c.update_layer("dim_line", stroke="#38BDF8")
    assert c.assert_stroke_contrast("dim_line", min_ratio=3.0) >= 3.0

    # Sparse layout guard (OS-E007) when strict_layout=True.
    sparse_canvas = Canvas(width=800, height=600, background="#0F172A", strict_layout=True)
    with (
        pytest.raises(SparseLayoutError) as exc_sparse,
        sparse_canvas.transaction("tiny_dot"),
    ):
        sparse_canvas.add_shape("rect", x=40, y=40, width=20, height=20, fill="#38BDF8", id="dot")
    assert exc_sparse.value.code == "OS-E007"
    assert "[SparseLayout]" in str(exc_sparse.value)


def test_invalid_asset_raises_os_e008(tmp_path: Path) -> None:
    """Verify missing or corrupt image files raise InvalidAssetError (OS-E008)."""
    c = Canvas(width=400, height=300, background="#0F172A")
    with pytest.raises(InvalidAssetError) as exc_missing:
        c.add_image(tmp_path / "does_not_exist.png", x=10, y=10)
    assert exc_missing.value.code == "OS-E008"

    corrupt = tmp_path / "corrupt.png"
    corrupt.write_bytes(b"not a real png file")
    with pytest.raises(InvalidAssetError) as exc_corrupt:
        c.add_image(corrupt, x=10, y=10)
    assert exc_corrupt.value.code == "OS-E008"


def test_proportion_heuristics_audit() -> None:
    """Verify audit_proportions() scores balanced vs skewed layouts deterministically."""
    good = Canvas(width=800, height=600, background="#0F172A")
    with good.transaction("balanced"):
        card = good.add_shape("rect", width=640, height=440, fill="#1E293B", id="card")
        good.align_to(card.id, anchor=Anchor.CENTER)
        h1 = good.add_text("HEADLINE", font_size=56, color="#FFFFFF", id="h1")
        good.align_to(h1.id, target=card.id, anchor=Anchor.TOP_CENTER, margin=48.0)
        body = good.add_text("Supporting body copy", font_size=22, color="#CBD5E1", id="body")
        good.place_below(body.id, h1.id, gap=24.0, align="center")
    good_report = good.audit_proportions()
    assert good_report["score"] >= 85
    assert good_report["typography_ratio"] >= 2.0

    bad = Canvas(width=800, height=600, background="#0F172A")
    with bad.transaction("skewed"):
        bad.add_text("One", x=4, y=4, font_size=22, color="#FFFFFF", id="t1")
        bad.add_text("Two", x=4, y=40, font_size=24, color="#FFFFFF", id="t2")
    bad_report = bad.audit_proportions()
    assert bad_report["score"] < good_report["score"]
    assert len(bad_report["warnings"]) >= 2
