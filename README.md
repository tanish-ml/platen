# OpenStudio (`openstudio-design`) v3.5-rc

> **The Headless, Deterministic Design Compiler for AI Agents — unifying `SpatialAST` + transactional `auto_fix()`, native `typst-py` + offline `mitex` PDF publishing, declarative `Scene.from_spec()` blocks, `<os-*>` HTML-Native Bridge, vector SVG charts (`FacetGrid`, confidence bands, dual Y-axes), 36 offline SVG motifs, analytical spring/stagger `openstudio.motion`, and zero-install `uvx openstudio-design-mcp` ($\le$ 150 MB headless core).**

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB.svg)](pyproject.toml)
[![Typing: mypy --strict](https://img.shields.io/badge/mypy-strict-2A6DB2.svg)](pyproject.toml)
[![Benchmark](https://img.shields.io/badge/AI_Benchmark-56%2F56_(100%25)-22C55E.svg)](BENCHMARK_REPORT.md)

*(Note: Distributed on PyPI as `openstudio-design` with Python import `openstudio` — distinct from the U.S. DOE OpenStudio building-energy modeling toolkit.)*

---

## Quickstart (`uvx` & CLI)

```bash
# Zero-install MCP server for Claude Desktop, Cursor, or Antigravity
uvx openstudio-design-mcp

# Verify local setup (Chromium, Typst/MiTeX, bundled fonts)
openstudio setup --check
openstudio init-mcp --client claude --uvx
```

---

## The 3-Tier Progressive Workflow

OpenStudio v3.0 lets both humans and AI agents start fast at high abstraction and drop down to raw pixels only when needed:

1. **Tier 1 — `plan_design()` + `Scene.from_spec()` + `<os-*>` HTML Bridge:** Call `plan_design(intent, medium="poster")` for a multi-parent `Style`, active `Design Directive`, and top 3 CI-verified Taste Cookbook idioms; compose via declarative `Scene.from_spec()` semantic blocks or `HtmlBlock` with inline `<os-icon>`, `<os-motif>`, `<os-boolean>`, `<os-shader>`, `<os-chart>` (vector SVG), `<os-math>`, and `<os-image>` tags, then self-heal locally with `canvas.auto_fix(max_passes=3)`.
2. **Tier 2 — Native `typst-py` Publishing, Vector SVG Charts & Choreographed Motion:** Compile Markdown + inline/display LaTeX math (`mitex 0.2.8`) + vector SVG charts (`LineChart` with `band_low`/`band_high` and `secondary_y`, `FacetGrid` small multiples) to publication-grade PDF via `doc.export_pdf(..., backend="typst")`, animate with `openstudio.motion` (`spring`, `cubic_bezier`, `stagger_children`, `reveal_lines`, `wipe_transition`, `beat_locked_end_card`), and reflow across aspect ratios via `reformat(..., targets=("1:1", "16:9", "9:16", "A4"))`.
3. **Tier 3 — Raw Procedural / Vector / Timeline / Visual QA:** Drop down to `openstudio.advanced` (`VectorPath` booleans, pure-math procedural drawing, 16 Photoshop blend modes, keyframed `Timeline` choreography), `render_contact_sheet()`, `diff_visual()`, and `openstudio watch script.py` hot-reload.

---

## What OpenStudio Is

Traditional creative tools (Photoshop, Illustrator, Canva, Word, Premiere) lock state behind opaque GUI menus and pixel-guessing mouse clicks. **OpenStudio** inverts that architecture:

- **Python Code Is the Source of Truth:** Every graphic, vector illustration, multi-page report, slide deck, and animated video is built through typed, transactional Python APIs (`openstudio.Canvas`, `openstudio.Document`, `openstudio.Timeline`).
- **Compiler-Style Spatial Verification:** Instead of guessing coordinates or visually hoping nothing overlaps, OpenStudio enforces deterministic spatial bounds (`OS-E001`), text non-overlap (`OS-E002`), WCAG contrast (`OS-E003`), glyph coverage (`OS-E005`), page overflow (`OS-E101`), and audio/video sync (`OS-E301`/`OS-E302`) — with **atomic copy-on-write rollback** on every failed transaction.
- **Zero-Copy Cross-App Composability:** Embed live `Canvas` graphics directly into `Document` PDFs/DOCX files or animate them on `Timeline` tracks in memory with zero intermediate disk I/O.
- **Human + AI Co-Editing:** Connect any external LLM via the sandboxed **Model Context Protocol (MCP)** server (`openstudio mcp`), or open the decoupled **PySide6 Desktop Studio Workstation** (`openstudio viewport`) to drag layers visually and emit synchronized Python code.

> **New to OpenStudio?** Read the step-by-step **[USERMANUAL.md](USERMANUAL.md)** for copy-pasteable guides to every tool, or **[AGENTS.md](AGENTS.md)** for the AI agent control manual.

---

## Complete Capabilities Matrix

| Subsystem | Core Capabilities | Export & Integration |
| :--- | :--- | :--- |
| **`openstudio.Canvas`** *(Vector, Math, Photoshop & Canva)* | `VectorPath` (cubic/quadratic Beziers, arcs, Catmull-Rom splines, 2D boolean `union`/`subtract`/`intersect`/`xor`, `offset`), **Pure-Math Drawing** (`add_parametric_curve`, `add_polar_curve`, `add_implicit_contour` Marching Squares, `add_lsystem`, `add_voronoi`), **Text-on-Path**, **Non-Destructive `AdjustmentLayer`** (`Curves`, `Levels`, `HSL`, `GradientMap` global or clipped), **All 16 Photoshop Blend Modes**, **`LayerStyle`** (`DropShadow`, `InnerShadow`, `OuterGlow`, `StrokeOutline`), **`ClippingMask`** (`clip_to`), **`SmartPalette`**, **`add_collage_grid`** (`hero_left`, `triptych`, `bento_4`, `magazine`), `auto_contrast_pill`, `FlexContainer`, `RichTextLayer`, `GroupLayer`, `fit_text_to_box`, `BrandTheme`, `extract_image_palette` | Lossless **PNG** (`scale=2.0` Retina), standards-compliant **SVG**, NumPy `ndarray`, portable `.osproj` JSON |
| **`openstudio.Document`** *(Publishing, Reports & Decks)* | `A4`, `LETTER`, `16:9` slides, Two-Pass Deterministic Box-Model Layout Solver, cross-page `Paragraph`/`BulletList` splitting, `Heading(keep_with_next=True)` orphan control, multi-page `Table(repeat_header=True)`, `Grid`, `Chart` (bar/line/donut), `Callout`, `MetricStrip`, `Footnote`, clickable `link_url`, auto-numbered `TableOfContents`, `PageBreak`, running headers/footers, `Document.from_markdown()`, bidirectional `Document.from_docx()`, `fill_slots()` templates, `preflight_audit()` QA scoring (`0–100`) | Vector **PDF** (ReportLab), editable **DOCX** (`python-docx`), 144+ DPI **PNG** page rasters (`pypdfium2`) |
| **`openstudio.Timeline`** *(Motion Graphics & Video)* | Multi-track compositing, `Keyframe` easing (`linear`, `ease_in`, `ease_out`, `ease_in_out`, `spring`), `Camera2D` virtual rig (zoom/pan/rotate), sequential `append_clip`/`add_pause` choreography, kinetic `Caption` subtitles, `AudioTrack`/`AudioClip` PCM synthesis & WAV mixing, `render_waveform_canvas()`, `AnimatedCounterClip`, `AnimatedChartClip`, `render_frames_parallel()` | H.264 **MP4** (AAC audio muxed via `imageio-ffmpeg`), animated **GIF**, **SRT** subtitles, PNG frame sequences |
| **Core & Native Accel** | `openstudio.core.accel` (**Rust PyO3 + Rayon** native kernels with automatic **NumPy** fallback), `RenderCache` SHA-256 content-addressed layer/frame cache, `FontRegistry` custom `.ttf`/`.otf` & OS font discovery, `VersionedStateGraph` time-travel `.undo()`/`.redo()`/`.diff_versions()` | Strictly headless (`0` GUI imports in `openstudio/`) |
| **AI Agent, MCP & Desktop UI** | Sandboxed stdio MCP server (`SafeScriptExecutor` AST whitelist + path jail + timeout + LRU sessions), `openstudio init-mcp` one-command setup for Claude/Gemini/Cursor, auto-generated JSON schemas (`agent_kit/schemas/*.json`), 24-task LLM benchmark harness, decoupled **PySide6 Studio Workstation** with bidirectional drag-to-code | `openstudio` CLI (`run`, `mcp`, `init-mcp`, `viewport`, `schemas`, `doctor`) |

---

## Installation & Rust Acceleration Setup

### Standard Installation (Pure Python + NumPy)

```bash
# Core headless SDK (zero GUI dependencies)
pip install openstudio-ai

# Optional: Live PySide6 Desktop Studio Workstation
pip install "openstudio-ai[desktop]"

# Optional: Development & test tooling (pytest, ruff, mypy)
pip install "openstudio-ai[dev]"
```

From a local clone:

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -e ".[dev,desktop]"
.\.venv\Scripts\openstudio.exe doctor
```

### Optional Rust Native Acceleration (`rust_core/` via PyO3 + Rayon)

OpenStudio includes a targeted Rust native extension crate in `rust_core/` accelerating hot pixel-compositing inner loops (`blend_buffers` across all 16 Photoshop blend modes, 256-entry RGB `apply_tone_lut`, separable linear-time `box_blur_rgba`, cubic Bezier evaluation, and polygon bounds/area).

If you have the Rust toolchain (`rustc` + `cargo`) installed:

```bash
pip install "openstudio-ai[rust]"   # installs maturin
maturin develop --release --manifest-path rust_core/Cargo.toml
```

Verify which backend is active at runtime:

```python
import openstudio
print(openstudio.accel_backend())  # "rust" if compiled, otherwise "numpy"
```

If `openstudio._native` is not compiled on a host, OpenStudio falls back automatically to identical pure-NumPy kernels with zero configuration changes.

---

## Technical Architecture (For Engineers)

### End-to-End Rendering Pipeline

```mermaid
flowchart LR
    Code["Python SDK / MCP Script / Desktop UI"] --> Graph["VersionedStateGraph<br/>(CoW Transactions + Undo/Redo)"]
    Graph --> Layout["Geometry & Layout Solver<br/>(Anchors, Flex, Two-Pass Pagination)"]
    Layout --> Eval["Vector & Math Evaluator<br/>(VectorPath Booleans, SafeMathExpr AST)"]
    Eval --> Cache["SHA-256 RenderCache<br/>(Layer & Frame Memoization)"]
    Cache --> Accel["openstudio.core.accel<br/>(Rust PyO3+Rayon / NumPy Fallback)"]
    Accel --> Out["Export Backends<br/>(PNG, SVG, PDF, DOCX, GIF, MP4, SRT)"]
    Graph -.->|Non-blocking WS| UI["desktop_app (PySide6)<br/>Live Preview & Code Emitter"]
```

### Rust PyO3 + Rayon vs. Pure-NumPy Fallback Contract

- `openstudio/core/accel.py` attempts `from openstudio import _native` at import time and sets `accel_backend()` to `"rust"` or `"numpy"`.
- Both backends expose identical signatures for `blend_buffers`, `apply_tone_lut`, `box_blur_rgba`, `evaluate_bezier_cubic`, and `polygon_area_and_bounds`.
- `tests/test_native_accel.py` enforces **numerical parity (`np.allclose(..., atol=1)` uint8)** across all 16 blend modes, tone LUTs, blurs, and Bezier evaluations so outputs remain visually deterministic regardless of backend.

### Security & Determinism Architecture

- **MCP Execution Sandbox (`openstudio/sandbox.py`):** Every script submitted to `execute_script` is parsed via `ast.parse()` **before execution**. Dangerous imports (`subprocess`, `socket`, `shutil`, `ctypes`, `importlib`) and calls (`eval`, `exec`, `__import__`, `os.system`) raise `SandboxSecurityError` (`OS-E601`) with line numbers. File I/O is path-jailed to `workspace/` and `agent_kit/`, guarded by a wall-clock timeout and bounded LRU session manager (`max_sessions=16`).
- **Zero-`eval` Math Engine (`openstudio/canvas/math_art.py`):** `SafeMathExpr` compiles math formulas (`sin(3*t)`, `x**2 + y**2 - 1`) via a strict AST node whitelist (`BinOp`, `UnaryOp`, `Name`, `Constant`, whitelisted `Call`). Arbitrary attribute access, lambdas, or dunder calls raise `ValueError` immediately.
- **Determinism & Headless Isolation:** All procedural generators (`add_voronoi`, palette k-means) use explicit seeds; `tests/test_headless_isolation.py` verifies `PySide6` is never imported anywhere inside `openstudio/`.

### Schema Generation, MCP Integration & Developer Workflow

- **Machine-Readable API Schemas:** `agent_kit/generate_schemas.py` parses live Python type hints and NumPy docstrings into `agent_kit/schemas/canvas_api.json`, `document_api.json`, and `timeline_api.json`.
- **One-Command MCP Client Config:**
  ```bash
  openstudio init-mcp --client claude   # or: gemini, cursor, generic
  ```
- **Developer Verification Gate** (enforced in `.github/workflows/ci.yml`):
  ```bash
  ruff check .
  ruff format --check .
  mypy --strict openstudio
  python -m agent_kit.generate_schemas --verify
  QT_QPA_PLATFORM=offscreen pytest -v
  ```
- **Adding New Layers / Adjustments:** Subclass `Layer` in `openstudio/canvas/layers.py` (include all state fields in `to_dict()` for accurate `RenderCache` invalidation), implement rasterization in `openstudio/canvas/renderer.py`, expose a builder method with full NumPy docstrings on `Canvas` in `openstudio/canvas/project.py`, export in `__init__.py`, and regenerate schemas.

---

## AI Self-Repair Benchmark (`24/24` Pass Rate)

Run the full 24-task suite offline (`OfflineOracleProvider`) or against any OpenAI-compatible LLM (`OPENAI_BASE_URL` + `OPENAI_API_KEY`):

```bash
python -m agent_kit.benchmark_runner
```

| Category | Tasks | 1-Shot | Self-Repaired | Key Compiler Diagnostics Verified |
| :--- | :---: | :---: | :---: | :--- |
| **Canvas** | 6 (`C1`–`C6`) | 2/6 | **6/6 (100%)** | `OS-E001`, `OS-E002`, `OS-E003`, `OS-E201` |
| **Document** | 6 (`D1`–`D6`) | 5/6 | **6/6 (100%)** | `OS-E101` (16:9 overflow rollback) |
| **Timeline** | 3 (`T1`–`T3`) | 1/3 | **3/3 (100%)** | `OS-E301`, `OS-E302` (overlap & sync rollback) |
| **Cross-App** | 3 (`X1`–`X3`) | 2/3 | **3/3 (100%)** | `OS-E101` (embed width overflow) |
| **Vector & Math** | 3 (`V1`–`V3`) | 2/3 | **3/3 (100%)** | `SafeMathExpr` AST rejection & repair |
| **Photoshop & Canva** | 3 (`P1`–`P3`) | 2/3 | **3/3 (100%)** | `SmartPalette` validation & `ClippingMask` |
| **Total** | **24** | **14/24** | **24/24 (100%)** | See full table in [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md) |

---

## Golden Recipes (`agent_kit/recipes/`)

Every recipe is standalone and runnable via `openstudio run <recipe.py>`:

1. [`01_launch_banner.py`](agent_kit/recipes/01_launch_banner.py) — 1080p marketing hero banner with shadows, blend modes, and WCAG contrast verification.
2. [`02_executive_report.py`](agent_kit/recipes/02_executive_report.py) — Multi-page A4 vector PDF report with native charts, grids, and zero-copy `CanvasEmbed`.
3. [`03_cross_app_deck.py`](agent_kit/recipes/03_cross_app_deck.py) — 16:9 presentation deck + editable `.docx` export with `BrandTheme`, `GroupLayer`, and `fit_text_to_box`.
4. [`04_animated_launch_teaser.py`](agent_kit/recipes/04_animated_launch_teaser.py) — Keyframed 30fps teaser video (`.mp4` + `.gif` + `.srt`) with `Camera2D` rig and kinetic captions.
5. [`05_studio_showcase.py`](agent_kit/recipes/05_studio_showcase.py) — `FlexContainer`, `RichTextLayer`, `Document.from_docx()` roundtrip, `MetricStrip`, and audio-muxed `.mp4`.
6. [`06_math_vector_illustration.py`](agent_kit/recipes/06_math_vector_illustration.py) — Pure-math geometric poster (Voronoi, Lissajous, polar rose, L-system, boolean `VectorPath`, `ConicGradient`, `TextOnPath`, PNG + SVG).
7. [`07_photoshop_compositing_poster.py`](agent_kit/recipes/07_photoshop_compositing_poster.py) — Magazine poster with `SmartPalette`, `add_collage_grid`, `ClippingMask`, clipped `GradientMapAdjustment`, `CurvesAdjustment`, `OuterGlow`, and `auto_contrast_pill`.

---

## Documentation & Governance

- **[USERMANUAL.md](USERMANUAL.md)** — Complete step-by-step practical guide with runnable examples for every feature.
- **[AGENTS.md](AGENTS.md)** — Self-contained AI agent control manual and exception self-repair reference.
- **[ARCHITECTURE.md](ARCHITECTURE.md)** — Deep technical design, state graph, geometry math, and IPC protocol.
- **[CONTRIBUTING.md](CONTRIBUTING.md)** — Local setup, coding standards, and pull request checklist.
- **[SECURITY.md](SECURITY.md)** — AST sandbox security model and vulnerability disclosure.
- **[CHANGELOG.md](CHANGELOG.md)** — Full version history.
- **[LICENSE](LICENSE)** — Apache License 2.0.
