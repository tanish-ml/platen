"""Golden Recipe 02: Build a multi-page A4 executive report with grids and tables."""

from __future__ import annotations

from pathlib import Path


def build_executive_report(output_dir: str | Path = "workspace/02_executive_report") -> Path:
    """Create, verify layout, and export the golden A4 executive report PDF and PNGs.

    Parameters
    ----------
    output_dir : str or Path, default="workspace/02_executive_report"
        Output directory receiving ``report.pdf`` and per-page PNG previews.

    Returns
    -------
    Path
        Resolved ``Path`` to the exported vector PDF report.
    """
    raise NotImplementedError("Phase 0 stub: build_executive_report is implemented in Phase 5.")


__all__ = ["build_executive_report"]
