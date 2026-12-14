"""Executable documentation & Golden Surface parity tests for OpenStudio v3.0-alpha."""

from __future__ import annotations

import inspect
import os
import re
from pathlib import Path
from typing import Any

import pytest

import openstudio
from openstudio import (
    GOLDEN_API,
    AnimatedHtmlClip,
    BarChart,
    Canvas,
    Document,
    HtmlBlock,
    LineChart,
    Style,
    Timeline,
    diff_visual,
    golden_surface_manifest,
    reformat,
    render_contact_sheet,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
pytestmark = pytest.mark.slow
DOC_FILES = (
    REPO_ROOT / "AGENTS.md",
    REPO_ROOT / "USERMANUAL.md",
    REPO_ROOT / "README.md",
)

_PY_FENCE_RE = re.compile(r"```python\s*\n(.*?)```", flags=re.DOTALL)


def _extract_runnable_snippets() -> list[tuple[str, int, str]]:
    """Extract self-contained runnable Python snippets from primary Markdown docs."""
    snippets: list[tuple[str, int, str]] = []
    skip_markers = (
        "...",
        "your_script.py",
        "proj.inspect_state()",
        "banner.export_png",
        "openstudio mcp",
        "openstudio watch",
        "openstudio.mcp_server",
        "existing.docx",
        "template.osproj",
        "input.png",
        "photo.jpg",
        "logo.png",
        "product.png",
        "background.jpg",
        "voiceover.wav",
        "narration.wav",
        "music.wav",
        "audio.wav",
        "custom.ttf",
        "BrandDisplay.ttf",
        "path/to/",
        "verify_visual(",
        "def build_scene",
        "export_mp4(",
        "ManimClip(",
        "from PIL import Image\nimg = Image.open",
    )
    for doc_path in DOC_FILES:
        if not doc_path.is_file():
            continue
        text = doc_path.read_text(encoding="utf-8")
        for idx, match in enumerate(_PY_FENCE_RE.finditer(text), start=1):
            code = match.group(1).strip()
            if not code:
                continue
            if "openstudio" not in code:
                continue
            if "import " not in code:
                continue
            if any(marker in code for marker in skip_markers):
                continue
            # Skip pure signature reference blocks that contain bare type-annotated method headers.
            if re.search(r"^[a-z_]+\.[a-z_]+\([^)]*:\s*[A-Za-z]", code, flags=re.MULTILINE):
                continue
            snippets.append((doc_path.name, idx, code))
    return snippets


def test_golden_surface_and_advanced_backward_compatibility() -> None:
    """Verify GOLDEN_API stays tight (15-20 symbols) while V1/V2 top-level imports still work."""
    assert 15 <= len(GOLDEN_API) <= 20
    manifest = golden_surface_manifest()
    assert manifest["symbol_count"] == len(GOLDEN_API)
    assert manifest["advanced_module"] == "openstudio.advanced"
    for sym in GOLDEN_API:
        assert hasattr(openstudio, sym)
        assert sym in openstudio.__all__

    # Backward-compatible lazy resolution of advanced symbols must remain intact.
    assert hasattr(openstudio.advanced, "VectorPath")
    assert hasattr(openstudio.advanced, "SpatialBoundsError")
    assert openstudio.VectorPath is openstudio.advanced.VectorPath
    assert openstudio.Keyframe is openstudio.advanced.Keyframe
    assert openstudio.Anchor is openstudio.advanced.Anchor


def test_signature_parity_across_core_golden_apis() -> None:
    """Validate canonical parameter names on core Golden Surface classes and functions."""
    tl_tx = inspect.signature(Timeline.transaction).parameters
    assert "validate_overlaps" in tl_tx
    assert "validate_sync" in tl_tx

    tl_clip = inspect.signature(Timeline.add_clip).parameters
    assert "transition_in" in tl_clip
    assert "opacity" in tl_clip

    shader_sig = inspect.signature(Canvas.add_surface_shader).parameters
    assert "opacity" in shader_sig
    assert "blend_mode" in shader_sig

    line_sig = inspect.signature(LineChart.from_df).parameters
    for expected in ("y_min", "y_max", "y_auto_domain", "show_legend", "transparent_bg"):
        assert expected in line_sig

    bar_sig = inspect.signature(BarChart.from_df).parameters
    for expected in ("y_min", "y_max", "y_auto_domain", "show_legend", "transparent_bg"):
        assert expected in bar_sig

    html_clip_sig = inspect.signature(AnimatedHtmlClip).parameters
    for expected in ("markup", "duration", "css_vars_fn", "beat_times", "quantize_steps"):
        assert expected in html_clip_sig

    assert "targets" in inspect.signature(reformat).parameters
    assert "labels" in inspect.signature(render_contact_sheet).parameters
    assert "style" in inspect.signature(Document.add_markdown).parameters
    assert "style" in inspect.signature(HtmlBlock).parameters
    assert callable(diff_visual)
    assert callable(Style.resolve)


_RUNNABLE_SNIPPETS = _extract_runnable_snippets()


@pytest.mark.parametrize(
    ("doc_name", "snippet_idx", "code"),
    _RUNNABLE_SNIPPETS,
    ids=[f"{name}#snippet_{idx}" for name, idx, _ in _RUNNABLE_SNIPPETS],
)
def test_doc_python_snippets_execute_cleanly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    doc_name: str,
    snippet_idx: int,
    code: str,
) -> None:
    """Execute every runnable Python code block from primary Markdown docs in an isolated cwd."""
    assert len(_RUNNABLE_SNIPPETS) >= 5
    (tmp_path / "workspace").mkdir(exist_ok=True)
    monkeypatch.chdir(tmp_path)
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("MPLBACKEND", "Agg")
    ns: dict[str, Any] = {"__name__": "__main__"}
    try:
        exec(compile(code, f"{doc_name}#snippet_{snippet_idx}", "exec"), ns, ns)  # noqa: S102
    except Exception as exc:
        pytest.fail(f"Doc snippet {doc_name}#snippet_{snippet_idx} failed: {exc}\n\n{code}")
