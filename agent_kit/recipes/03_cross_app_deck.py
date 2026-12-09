"""Golden Recipe 03: Build a 16:9 presentation deck with zero-copy embedded ``Canvas`` art."""

from __future__ import annotations

from pathlib import Path


def build_cross_app_deck(output_dir: str | Path = "workspace/03_cross_app_deck") -> Path:
    """Compose live ``Canvas`` graphics inside a 16:9 ``Document`` deck and export PDF/PNGs.

    Parameters
    ----------
    output_dir : str or Path, default="workspace/03_cross_app_deck"
        Output directory receiving ``deck.pdf`` and rasterized slide PNG previews.

    Returns
    -------
    Path
        Resolved ``Path`` to the exported vector PDF slide deck.
    """
    raise NotImplementedError("Phase 0 stub: build_cross_app_deck is implemented in Phase 5.")


__all__ = ["build_cross_app_deck"]
