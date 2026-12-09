# OpenStudio (`openstudio-ai`)

**An AI-Native, Headless-First Creative & Productivity Suite in Pure Python 3.11+.**

> **Package Note:** Published on PyPI as **`openstudio-ai`** (importing `openstudio` and exposing the `openstudio` CLI). This project is an AI-native creative & document engineering suite and is unrelated to the U.S. Department of Energy's OpenStudio building energy modeling toolkit.

> **Core Thesis:** Frontier LLMs fail at traditional creative software (Photoshop, Figma, Word, Keynote, Premiere) not because they lack design reasoning, but because GUI software forces them to guess raw pixels and click brittle UI trees. When creative tools are built **code-first, deterministic, and strictly headless**—with declarative relative layout, atomic copy-on-write transactions, and compiler-style spatial errors—any LLM can design banners, vector SVGs, editable Word/PDF reports, slide decks, and H.264 motion videos with 100% reliability and zero GUI automation.

---

## System Architecture

```mermaid
flowchart LR
    LLM["LLM Coding Agent / MCP Client"] -->|"Python SDK / CLI / MCP"| Core

    subgraph Core["openstudio (Strictly Headless — Zero PySide6 / X11 / Wayland)"]
        Engine["core: Rect, Anchors, BrandTheme, Vera TTF Fonts, VersionedStateGraph, Undo/Redo, IPC"]
        Canvas["Canvas: 2D Raster/Vector Engine (GroupLayer, fit_text_to_box, Gradients, SVG, 2x PNG)"]
        Doc["Document: Publishing Engine (PDF, DOCX, Auto-ToC, Split Tables, Charts, Markdown, Slots)"]
        Timeline["Timeline: Motion & Video Engine (Camera2D, Kinetic Captions/SRT, Audio Sync, H.264 MP4)"]
        Canvas --> Engine
        Doc --> Engine
        Timeline --> Engine
        Canvas -.->|"Zero-Copy RGBA Buffer"| Doc
        Canvas -.->|"Live Scene Clips"| Timeline
        Timeline -.->|"Hero Frame Adapter"| Doc
    end

    Core -->|"Non-blocking JSON + PNG Frames (<50ms)"| WS["Local WebSocket (ws://127.0.0.1:8765)"]
    WS -->|"Live Studio Workstation"| Studio["desktop_app (PySide6 Workstation: Inspector, Themes, Recipes, Export)"]
    Core -->|"Introspection"| Kit["agent_kit (JSON Schemas, 4 Golden Recipes, 18-Task Benchmark)"]
```

### Three Production Headless Engines in One SDK
1. **`openstudio.Canvas` (2D Design & Vector Engine):** Patch-based Pillow + NumPy compositor with `FlexContainer` auto-layout (row/column/wrap/reflow), mixed-style `RichTextLayer` (`TextSpan` bold/color/underline/highlight pills), vector `PathLayer` (polylines, quadratic Beziers, dashed strokes, `ArrowHead`), NumPy `extract_image_palette()`, `BrandTheme` design tokens, hierarchical `GroupLayer`, `fit_text_to_box()`, focal-point `"cover"` cropping, gradients, 7 blend modes, WCAG 2.1 contrast auditing, 2x Retina PNG & vector **SVG export**, and `.osproj` save/load.
2. **`openstudio.Document` (Publishing & Microsoft Word Engine):** Deterministic two-pass box-model layout solver (`A4`, `LETTER`, `16:9`) with bidirectional **`Document.from_docx()`** ingestion, KPI `MetricStrip`, page `Footnote`, clickable PDF/DOCX hyperlinks (`link_url`), `Heading` orphan prevention (`keep_with_next`), multi-page split `Table` (`repeat_header`), auto-numbered `TableOfContents`, `PageBreak`, native vector `Chart`, `Callout`, `Document.from_markdown()`, `fill_slots()`, **zero-copy `CanvasEmbed`**, vector PDF, PNG, and editable **`.docx` export**.
3. **`openstudio.Timeline` (Motion, Audio & Video Engine):** Multi-track keyframed motion sequencer with Motion-Canvas-style sequential choreography (`track.append_clip`, `add_pause`, ripple `set_clip_duration`), real PCM `AudioTrack` / `AudioClip` synthesis & `.wav` mixing into **H.264 + AAC `.mp4`**, `render_waveform_canvas()`, Remotion-style `AnimatedCounterClip` & `AnimatedChartClip`, `Camera2D` pan/zoom/rotation rig, kinetic `Caption` + `.srt`, `AudioCue` sync validation (`OS-E302`), multi-worker `render_frames_parallel()`, and 3-way `Canvas -> Timeline -> Document` composability.
4. **`desktop_app` (Bidirectional PySide6 Studio Workstation):** Live WebSocket observer **and** interactive co-editor supporting click-and-drag layer snapping, live property spinboxes (`X`, `Y`, `Width`, `Height`, `Opacity`, `Font Size`, `Color`), Undo/Redo, BrandTheme live switcher, Recipe Launcher (`01`–`05`), and a **"Copy Python Code"** emitter (`desktop_app/code_emitter.py`) keeping visual tweaks and AI scripts 100% synchronized.

---

## Quickstart

### 1. Install
```powershell
# From PyPI (headless core) or with optional PySide6 Studio Workstation:
pip install openstudio-ai
pip install "openstudio-ai[desktop]"

# Or from source in a local virtual environment:
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,desktop]"
.\.venv\Scripts\openstudio.exe doctor
```

### 2. Headless Python SDK (3-Way Zero-Copy Pipeline)
```python
from openstudio import (
    Anchor, AudioCue, BrandTheme, Canvas, Caption, Document,
    Easing, FontStyle, Keyframe, Timeline,
)

theme = BrandTheme.resolve("midnight_pro")

# 1. Design a 2D hero graphic with BrandTheme & auto-fit typography
hero = Canvas(640, 360, theme=theme, id="hero")
with hero.transaction("compose", validate_bounds=True, forbid_text_overlap=True):
    title = hero.add_text("OpenStudio Production Suite", font_style=FontStyle.BOLD, font_size=56, color=theme.text_primary, id="title")
    hero.fit_text_to_box(title.id, max_width=560.0, max_height=80.0)
    hero.align_to(title.id, anchor=Anchor.CENTER)
hero.assert_contrast("title", min_ratio=4.5)
hero.export_svg("workspace/hero.svg")

# 2. Animate with Camera2D, kinetic captions, and H.264 MP4 export
tl = Timeline(640, 360, fps=30, theme=theme, id="teaser")
with tl.transaction("animate", validate_sync=True):
    tl.add_clip("main", hero, start=0.0, duration=1.5, opacity=[Keyframe(0.0, 0.0), Keyframe(0.4, 1.0, Easing.EASE_OUT)])
    tl.camera.add_keyframe(0.0, zoom=1.0, easing="ease_in_out")
    tl.camera.add_keyframe(1.5, zoom=1.15, x=12.0)
    tl.add_captions([Caption(0.1, 1.4, "Headless Motion & Video", highlight_word="Video")])
    tl.add_audio_cue(AudioCue(id="bed", start=0.0, duration=1.45))
tl.export_mp4("workspace/teaser.mp4")

# 3. Embed a sampled Timeline keyframe zero-copy into PDF + editable Word (.docx)
doc = Document(size="16:9", title="Launch Summary", theme=theme)
doc.set_footer("Page {page} of {total}")
with doc.transaction("slide"):
    doc.add_heading("3-Way Zero-Copy Architecture", level=1)
    doc.add_canvas_embed(tl.frame_as_canvas(0.75), width=460.0, caption="Sampled at t = 0.75s")
doc.export_pdf("workspace/summary.pdf")
doc.export_docx("workspace/summary.docx")
```

### 3. Unified CLI & Native MCP Server
```powershell
# Run any script or verify JSON schemas
openstudio run agent_kit/recipes/01_launch_banner.py
openstudio schemas --verify

# Launch the optional PySide6 Studio Workstation
openstudio viewport

# Start the stdio Model Context Protocol (MCP) server (AST-sandboxed + LRU sessions)
openstudio mcp

# Generate a ready-to-use MCP client JSON config (claude, gemini, cursor, generic)
openstudio init-mcp --client claude --write
```

MCP server exposes `execute_script`, `inspect_workspace`, `get_api_schema`, `list_recipes`, `export_artifact`, and `list_brand_themes` tools plus `openstudio://docs/agents` and `openstudio://schemas/{canvas,document,timeline}` resources:
```json
{
  "mcpServers": {
    "openstudio": {
      "command": "openstudio",
      "args": ["mcp"]
    }
  }
}
```

---

## Self-Repair Benchmark Results (18 Production Tasks)

Run via `python -m agent_kit.benchmark_runner` (supports any OpenAI-compatible endpoint via `--model` + `OPENAI_BASE_URL` / `OPENAI_API_KEY`, or deterministic CI mode via `OfflineOracleProvider`). Full output in [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md):

| ID | Category | Task | 1-Shot | Repaired | Turns | Exceptions Caught |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| C1 | Canvas | Gradient Hero Card & WCAG Contrast | FAIL | **PASS** | 2 | `OS-E003:ContrastError` |
| C2 | Canvas | Rotated Accent Badge & Bounds Repair | FAIL | **PASS** | 2 | `OS-E001:SpatialBoundsError` |
| C3 | Canvas | Distributed 3-Card Row Without Overlap | FAIL | **PASS** | 2 | `OS-E002:LayerOverlapError` |
| C4 | Canvas | BrandTheme, GroupLayer Alignment & SVG Export | **PASS** | **PASS** | 1 | `None` |
| C5 | Canvas | Auto-Fit Typography (`fit_text_to_box`) & Locked Layer Repair | FAIL | **PASS** | 2 | `OS-E201:InvalidTransactionError` |
| C6 | Canvas | Focal-Point Cover Cropping & Extended Blend Modes | **PASS** | **PASS** | 1 | `None` |
| D1 | Document | A4 Report with Native Bar Chart & Callout | **PASS** | **PASS** | 1 | `None` |
| D2 | Document | Markdown-to-Document Compiler with GFM Table | **PASS** | **PASS** | 1 | `None` |
| D3 | Document | 16:9 Slide Deck Overflow Recovery | FAIL | **PASS** | 2 | `OS-E101:LayoutOverflowError` |
| D4 | Document | Editable Microsoft Word (`.docx`) Publishing Pipeline | **PASS** | **PASS** | 1 | `None` |
| D5 | Document | Smart Pagination: Auto-ToC, Orphan Prevention & Split Table | **PASS** | **PASS** | 1 | `None` |
| D6 | Document | Template Slot Hydration (`fill_slots`) with Live Canvas | **PASS** | **PASS** | 1 | `None` |
| T1 | Timeline | Keyframed Opacity & Easing Intro | **PASS** | **PASS** | 1 | `None` |
| T2 | Timeline | Track Overlap Detection & Self-Repair | FAIL | **PASS** | 2 | `OS-E301:TimelineOverlapError` |
| T3 | Timeline | Camera2D Rig, Kinetic Captions & Audio Sync Self-Repair | FAIL | **PASS** | 2 | `OS-E302:TimelineSyncError` |
| X1 | Cross-App | Zero-Copy Canvas Embedded in 16:9 Document Grid | **PASS** | **PASS** | 1 | `None` |
| X2 | Cross-App | 3-Way Pipeline: Canvas -> Timeline -> Document | **PASS** | **PASS** | 1 | `None` |
| X3 | Cross-App | Cross-App Embed Width Overflow Self-Repair | FAIL | **PASS** | 2 | `OS-E101:LayoutOverflowError` |

**Summary:** `55.6%` (10/18) 1-shot -> **`100.0%` (18/18) self-repaired pass rate** across all 7 OpenStudio compiler error codes (`OS-E001`, `OS-E002`, `OS-E003`, `OS-E101`, `OS-E201`, `OS-E301`, `OS-E302`).

---

## Golden Recipes & Render Gallery

| Recipe | Command | Generated Outputs |
| :--- | :--- | :--- |
| **01 Launch Banner** | `openstudio run agent_kit/recipes/01_launch_banner.py` | `workspace/01_launch_banner.png` (1920x1080 hero card, drop shadow, WCAG AA) |
| **02 Executive Report** | `openstudio run agent_kit/recipes/02_executive_report.py` | `workspace/02_executive_report.pdf` + 2 rasterized A4 page PNGs |
| **03 Cross-App Deck** | `openstudio run agent_kit/recipes/03_cross_app_deck.py` | `workspace/03_cross_app_deck.pdf`, `.docx`, + 2 `16:9` slide PNGs (`BrandTheme`, `GroupLayer`, `fit_text_to_box`) |
| **04 Animated Teaser** | `openstudio run agent_kit/recipes/04_animated_launch_teaser.py` | `workspace/04_animated_launch_teaser.gif`, `.mp4` (H.264), `.srt`, + `04_launch_teaser_summary.pdf` (`Camera2D`, kinetic `Caption`, `AudioCue`) |
| **05 Studio Showcase** | `openstudio run agent_kit/recipes/05_studio_showcase.py` | `workspace/05_studio_showcase/`: `showcase_banner.png`/`.svg` (`FlexContainer`, `RichTextLayer`, `PathLayer`, palette), `showcase_report.pdf`/`.docx` (`from_docx`, `MetricStrip`, `Footnote`, links), `showcase_video.mp4` (`append_clip`, `AnimatedCounterClip`, `AnimatedChartClip`, audio-muxed AAC) |

---

## Documentation, Security & Governance

- [AGENTS.md](AGENTS.md) — Self-contained AI agent control manual & exception self-repair playbook.
- [ARCHITECTURE.md](ARCHITECTURE.md) — System topology, geometry/layout math, state graph, and IPC protocol.
- [REQUIREMENTS.md](REQUIREMENTS.md) — Formal functional (`FR-01`–`FR-15`) and non-functional (`NFR-01`–`NFR-10`) specifications.
- [SECURITY.md](SECURITY.md) — AST execution sandbox (`SandboxPolicy`), path jail, and timeout security model.
- [CONTRIBUTING.md](CONTRIBUTING.md) — Contributor workflow, strict typing, NumPy docstrings, and PR checklist.
- [CHANGELOG.md](CHANGELOG.md) — Complete release history from Phase 0 through v1.0.0.
- [LICENSE](LICENSE) — Apache License 2.0.
