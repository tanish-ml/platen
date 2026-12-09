"""Unit tests for unified 2D geometry, 9-point anchors, padding, and font resolution."""

from __future__ import annotations

from openstudio import Anchor, FontRegistry, FontStyle, Padding, Rect


def test_core_geometry_public_symbols() -> None:
    """Verify Phase 0 public geometry and font symbols expose expected attributes."""
    rect = Rect(x=10.0, y=20.0, width=100.0, height=50.0)
    padding = Padding(top=8.0, right=8.0, bottom=8.0, left=8.0)
    assert rect.width == 100.0
    assert padding.top == 8.0
    assert Anchor.CENTER.value == "center"
    assert FontStyle.BOLD.value == "bold"
    assert callable(FontRegistry.resolve_ttf_path)
