"""Golden Recipe 02: Multi-page A4 executive engineering report built with ``Document``."""

from __future__ import annotations

from pathlib import Path

from openstudio import Document, Paragraph


def build_executive_report(
    pdf_path: str | Path = "workspace/02_executive_report.pdf",
    pages_dir: str | Path = "workspace/02_executive_report_pages",
) -> tuple[Path, list[Path]]:
    """Build, validate, and export a 2-page A4 executive report with grids and tables.

    Parameters
    ----------
    pdf_path : str or Path, default="workspace/02_executive_report.pdf"
        Destination path for the vector PDF output.
    pages_dir : str or Path, default="workspace/02_executive_report_pages"
        Destination directory for rasterized page PNG previews.

    Returns
    -------
    tuple[Path, list[Path]]
        ``(written_pdf_path, written_png_paths)``.
    """
    doc = Document(size="A4", margins=48.0, title="OpenStudio Q4 Engineering Report", id="exec_rep")

    with doc.transaction("populate_executive_report", validate_layout=True):
        doc.add_heading("OpenStudio Q4 Architecture & Reliability Report", level=1)
        doc.add_paragraph(
            "OpenStudio replaces brittle GUI automation with deterministic Python composition. "
            "Every visual scene and multi-page document is verified by compiler-style spatial "
            "assertions before commit."
        )
        doc.add_divider()

        doc.add_heading("Executive Highlights", level=2)
        doc.add_grid(
            blocks=[
                Paragraph(
                    "Canvas Engine: Patch-based Pillow/NumPy compositor with 9-point anchoring, "
                    "separable blend modes, Gaussian drop shadows, and WCAG 2.1 contrast auditing.",
                    font_size=10.5,
                ),
                Paragraph(
                    "Document Engine: Two-pass deterministic box-model layout solver with shared "
                    "Bitstream Vera TrueType metrics, vector PDF export, and pypdfium2 previews.",
                    font_size=10.5,
                ),
            ],
            columns=2,
            gap=20.0,
        )

        doc.add_heading("Subsystem Performance & Compliance", level=2)
        doc.add_table(
            headers=["Subsystem", "Target SLA", "Verification Gate", "Status"],
            rows=[
                ["Canvas 1080p Compositor", "< 150 ms", "test_canvas.py", "PASS"],
                ["Document 2-Page PDF+PNG", "< 400 ms", "test_document.py", "PASS"],
                ["WebSocket IPC Broadcast", "< 50 ms", "test_core_transactions.py", "PASS"],
                [
                    "Headless GUI Isolation",
                    "0 PySide6 imports",
                    "test_headless_isolation.py",
                    "PASS",
                ],
            ],
        )

        doc.add_heading("Operational Guarantees", level=2)
        doc.add_bullet_list(
            [
                "Atomic copy-on-write state snapshots roll back cleanly on any spatial error.",
                "Structured JSON state trees allow agents to inspect exact bounding boxes.",
                "Optional PySide6 viewport observes executions strictly read-only over localhost.",
            ]
        )

        doc.add_page()
        doc.add_heading("Appendix: Self-Repair Diagnostics Reference", level=1)
        doc.add_paragraph(
            "When an AI agent triggers a boundary clip, text overlap, contrast failure, or "
            "slide overflow, OpenStudio rolls back the mutation and raises a typed diagnostic "
            "containing exact pixel or point deltas."
        )
        doc.add_table(
            headers=["Code", "Exception", "Primary Automated Remediation"],
            rows=[
                ["OS-E001", "SpatialBoundsError", "canvas.align_to(..., margin=48.0)"],
                ["OS-E002", "LayerOverlapError", "canvas.place_below(..., gap=16.0)"],
                ["OS-E003", "ContrastError", "canvas.update_layer(..., color=recommended)"],
                ["OS-E101", "LayoutOverflowError", "doc.add_page() or reduce height/font_size"],
            ],
        )

    doc.verify_layout()
    written_pdf = doc.export_pdf(pdf_path)
    written_pngs = doc.export_pages_png(pages_dir, prefix="page", dpi=144)
    return written_pdf, written_pngs


if __name__ == "__main__":
    pdf_out, png_outs = build_executive_report()
    print(f"Exported executive report -> {pdf_out} ({len(png_outs)} pages)")
