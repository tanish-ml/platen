"""Unit tests for 2D ``Canvas`` layers, effects, anchoring, and spatial assertions."""

from __future__ import annotations

from openstudio import (
    BlendMode,
    Canvas,
    ColorAdjustment,
    DropShadow,
    ImageLayer,
    Layer,
    ShapeLayer,
    TextLayer,
)


def test_canvas_scaffold_instantiation() -> None:
    """Verify Phase 0 ``Canvas`` and layer data models instantiate with typed defaults."""
    canvas = Canvas(width=1280, height=720, background="#0F172A", id="hero")
    shadow = DropShadow(blur_radius=12.0)
    adjustment = ColorAdjustment(contrast=1.1)
    shape = ShapeLayer(id="bg_card", shadow=shadow, adjustment=adjustment)
    text = TextLayer(id="headline", text="Hello", blend_mode=BlendMode.NORMAL)
    image = ImageLayer(id="photo", fit="cover")
    assert canvas.id == "hero"
    assert canvas.width == 1280
    assert canvas.height == 720
    assert isinstance(shape, Layer)
    assert isinstance(text, Layer)
    assert isinstance(image, Layer)
