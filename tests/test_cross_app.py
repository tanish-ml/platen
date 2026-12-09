"""Integration tests for zero-copy cross-app ``Canvas`` embedding inside ``Document``."""

from __future__ import annotations

from openstudio import Canvas, CanvasEmbed, Document
from openstudio.core.protocols import RenderableCanvas


def test_cross_app_renderable_canvas_protocol() -> None:
    """Verify ``Canvas`` satisfies the ``RenderableCanvas`` structural protocol."""
    canvas = Canvas(width=800, height=450, id="chart_canvas")
    doc = Document(size="16:9", id="deck")
    embed = CanvasEmbed(id="fig_1", canvas=canvas, caption="Live Chart")
    assert isinstance(canvas, RenderableCanvas)
    assert doc.id == "deck"
    assert embed.canvas is canvas
