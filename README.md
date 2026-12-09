# OpenStudio

**An AI-Native, Headless-First Creative & Productivity Suite in Pure Python 3.11+.**

> **Core Thesis:** Frontier LLMs fail at traditional creative software (Photoshop, Figma, Word, Keynote, Premiere) not because they lack design reasoning, but because GUI software forces them to guess raw pixels and click brittle UI trees. When creative tools are built **code-first, deterministic, and strictly headless**—with declarative relative layout, atomic copy-on-write transactions, and compiler-style spatial errors—any LLM can design banners, reports, slide decks, and motion sequences with 100% reliability and zero GUI automation.

---

## System Architecture

```mermaid
flowchart LR
    LLM["LLM Coding Agent / MCP Client"] -->|"Python SDK / CLI / MCP"| Core

    subgraph Core["openstudio (Strictly Headless — Zero PySide6 / X11 / Wayland)"]
        Engine["core: Rect, Anchors, Vera TTF Fonts, VersionedStateGraph, Undo/Redo, IPC"]
        Canvas["Canvas: 2D Raster/Vector Compositor (Gradients, Shadows, Transforms, WCAG)"]
        Doc["Document: Two-Pass PDF/PNG Engine (Grids, Tables, Charts, Callouts, Markdown)"]
        Timeline["Timeline: Keyframed Motion & GIF/Frame Sequencer"]
        Canvas --> Engine
        Doc --> Engine
        Timeline --> Engine
        Canvas -.->|"Zero-Copy RGBA Buffer"| Doc
        Canvas -.->|"Live Scene Clips"| Timeline
        Timeline -.->|"Hero Frame Adapter"| Doc
    end

    Core -->|"Non-blocking JSON + PNG Frames (<50ms)"| WS["Local WebSocket (ws://127.0.0.1:8765)"]
    WS -->|"Read-Only Live Observer"| Studio["desktop_app (PySide6 Studio Inspector)"]
    Core -->|"Introspection"| Kit["agent_kit (JSON Schemas, 4 Golden Recipes, 12-Task Benchmark)"]
```

### Three Composable Headless Engines in One SDK
1. **`openstudio.Canvas` (Mini-Photoshop):** Patch-based Pillow + NumPy 2D compositor with `LinearGradient` / `RadialGradient`, Gaussian drop shadows, separable blend modes (`normal`, `multiply`, `screen`, `overlay`), rotation/scale transforms, `LayerFilter`, 9-point `align_to` / `place_*` / `distribute_*` layout, WCAG 2.1 contrast auditing (`ContrastError`), and portable `.osproj` save/load.
2. **`openstudio.Document` (Mini-Word / Keynote):** Deterministic two-pass box-model layout solver (`A4`, `LETTER`, `16:9`) with `Heading`, `Paragraph`, `BulletList`, N-column `Grid`, `Table`, native vector `Chart` (`bar`, `line`, `donut`), `Callout` cards, running headers/footers, `Document.from_markdown()`, **zero-copy in-memory `CanvasEmbed`**, and vector PDF + `pypdfium2` PNG export.
3. **`openstudio.Timeline` (Mini-Premiere):** Multi-track keyframed motion sequencer (`linear`, `ease_in`, `ease_out`, `ease_in_out`, `spring`), clip transitions (`cut`, `crossfade`, `slide_left`), track overlap assertions (`TimelineOverlapError`), animated GIF / PNG sequence export, and 3-way `Canvas -> Timeline -> Document` composability.

---

## Quickstart

### 1. Install
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,desktop]"
.\.venv\Scripts\openstudio.exe doctor
```

### 2. Headless Python SDK (3-Way Zero-Copy Pipeline)
```python
from openstudio import (
    Anchor, Canvas, Document, Easing, FontStyle,
    Keyframe, LinearGradient, Timeline,
)

# 1. Design a 2D hero graphic with declarative anchoring (zero guessed pixels)
hero = Canvas(640, 360, background=LinearGradient("#0B1120", "#1E3A8A", angle=135.0), id="hero")
with hero.transaction("compose", validate_bounds=True, forbid_text_overlap=True):
    title = hero.add_text("OpenStudio", font_style=FontStyle.BOLD, font_size=48, color="#FFFFFF", id="title")
    hero.align_to(title.id, anchor=Anchor.CENTER)
hero.assert_contrast("title", min_ratio=4.5)

# 2. Animate it on a headless Timeline
tl = Timeline(640, 360, fps=30, id="teaser")
with tl.transaction("animate"):
    tl.add_clip("main", hero, start=0.0, duration=1.0, opacity=[Keyframe(0.0, 0.0), Keyframe(0.4, 1.0, Easing.EASE_OUT)])
tl.export_gif("workspace/teaser.gif")

# 3. Embed a sampled Timeline keyframe zero-copy into a vector PDF report
doc = Document(size="16:9", title="Launch Summary")
doc.set_footer("Page {page} of {total}")
with doc.transaction("slide"):
    doc.add_heading("3-Way Zero-Copy Architecture", level=1)
    doc.add_canvas_embed(tl.frame_as_canvas(0.5), width=460.0, caption="Sampled at t = 0.50s")
doc.export_pdf("workspace/summary.pdf")
```

### 3. Unified CLI & Native MCP Server
```powershell
# Run any script or verify JSON schemas
openstudio run agent_kit/recipes/01_launch_banner.py
openstudio schemas --verify

# Launch the optional read-only PySide6 Studio Inspector
openstudio viewport

# Start the stdio Model Context Protocol (MCP) server
openstudio mcp
```

MCP client configuration (Claude Desktop, Cursor, Gemini CLI, etc.):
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

## Self-Repair Benchmark Results

Run via `python -m agent_kit.benchmark_runner` (supports any OpenAI-compatible endpoint via `--model` + `OPENAI_BASE_URL` / `OPENAI_API_KEY`, or deterministic CI mode via `OfflineOracleProvider`). Full output in [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md):

| ID | Category | Task | 1-Shot | Repaired | Turns | Exceptions Caught | Time (ms) |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- | ---: |
| C1 | Canvas | Gradient Hero Card & WCAG Contrast | FAIL | **PASS** | 2 | `OS-E003:ContrastError` | 137.0 |
| C2 | Canvas | Rotated Accent Badge & Bounds Repair | FAIL | **PASS** | 2 | `OS-E001:SpatialBoundsError` | 8.3 |
| C3 | Canvas | Distributed 3-Card Row Without Overlap | FAIL | **PASS** | 2 | `OS-E002:LayerOverlapError` | 11.7 |
| D1 | Document | A4 Report with Native Bar Chart & Callout | **PASS** | **PASS** | 1 | `None` | 21.3 |
| D2 | Document | Markdown-to-Document Compiler with GFM Table | **PASS** | **PASS** | 1 | `None` | 16.9 |
| D3 | Document | 16:9 Slide Deck Overflow Recovery | FAIL | **PASS** | 2 | `OS-E101:LayoutOverflowError` | 36.0 |
| T1 | Timeline | Keyframed Opacity & Easing Intro | **PASS** | **PASS** | 1 | `None` | 19.2 |
| T2 | Timeline | Track Overlap Detection & Self-Repair | FAIL | **PASS** | 2 | `OS-E301:TimelineOverlapError` | 17.3 |
| T3 | Timeline | Multi-Track Slide Transition Sequence | **PASS** | **PASS** | 1 | `None` | 52.7 |
| X1 | Cross-App | Zero-Copy Canvas Embedded in 16:9 Document Grid | **PASS** | **PASS** | 1 | `None` | 24.3 |
| X2 | Cross-App | 3-Way Pipeline: Canvas -> Timeline -> Document | **PASS** | **PASS** | 1 | `None` | 15.4 |
| X3 | Cross-App | Cross-App Embed Width Overflow Self-Repair | FAIL | **PASS** | 2 | `OS-E101:LayoutOverflowError` | 12.8 |

**Summary:** `50.0%` 1-shot -> **`100.0%` (12/12) self-repaired pass rate** in `373.1 ms` total wall time.

---

## Golden Recipes & Render Gallery

| Recipe | Command | Generated Outputs |
| :--- | :--- | :--- |
| **01 Launch Banner** | `openstudio run agent_kit/recipes/01_launch_banner.py` | `workspace/01_launch_banner.png` (1920x1080 hero card, drop shadow, WCAG AA) |
| **02 Executive Report** | `openstudio run agent_kit/recipes/02_executive_report.py` | `workspace/02_executive_report.pdf` + 2 rasterized A4 page PNGs |
| **03 Cross-App Deck** | `openstudio run agent_kit/recipes/03_cross_app_deck.py` | `workspace/03_cross_app_deck.pdf` + 2 `16:9` slide PNGs with zero-copy `CanvasEmbed` |
| **04 Animated Teaser** | `openstudio run agent_kit/recipes/04_animated_launch_teaser.py` | `workspace/04_animated_launch_teaser.gif` (30fps) + `workspace/04_launch_teaser_summary.pdf` |

---

## Documentation & Engineering Standards

- [AGENTS.md](AGENTS.md) — Self-contained AI agent control manual & exception self-repair playbook.
- [ARCHITECTURE.md](ARCHITECTURE.md) — System topology, geometry/layout math, state graph, and IPC protocol.
- [REQUIREMENTS.md](REQUIREMENTS.md) — Formal functional (`FR-01`–`FR-15`) and non-functional (`NFR-01`–`NFR-10`) specifications.
- [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) — Phased build roadmap and verification gates.
