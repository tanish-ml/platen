# OpenStudio Implementation Plan

This document defines the phased execution blueprint for building **OpenStudio**—an AI-native, headless-first Python 3.11+ creative and document composition suite—in **6 strictly gated, verifiable stages (Phase 0 through Phase 5)**.

Every phase maintains strict acyclic module boundaries, zero GUI leakage into the `openstudio` core SDK, 100% `mypy --strict` type coverage, 100% NumPy-style docstrings enforced by `ruff`, and deterministic automated verification gates executed inside the project's local `.venv`.

---

## 1. Phase Dependency & Execution Topology

```mermaid
flowchart LR
    P0["Phase 0: Bootstrap, Packaging, Specs & Typed Stubs"] --> P1["Phase 1: openstudio.core (Geometry, Fonts, Graph, Errors, IPC)"]
    P1 --> P2["Phase 2: openstudio.canvas (Layers, Blends, Anchors, Assertions)"]
    P1 --> P3["Phase 3: openstudio.document (Layout Solver, PDF/PNG, CanvasEmbed)"]
    P2 --> P3
    P2 --> P4["Phase 4: desktop_app (Read-Only PySide6 Live Viewport & WS IPC)"]
    P3 --> P4
    P2 --> P5["Phase 5: agent_kit (JSON Schemas, Self-Repair Evals, Golden Recipes)"]
    P3 --> P5
    P4 --> P5
```

---

## 2. Consolidated Quality & Performance Gates

Every stage from Phase 0 onward must pass static quality checks, and Phases 1–5 progressively unlock functional, architectural, and latency SLA gates:

| Gate Category | Command / Verification Mechanism | Target SLA / Exit Criterion |
| :--- | :--- | :--- |
| **Lint & Docstrings** | `.\.venv\Scripts\ruff.exe check .` | Exit code `0` (`E,F,I,UP,B,SIM,D` + NumPy convention, `<= 100` cols) |
| **Code Formatting** | `.\.venv\Scripts\ruff.exe format --check .` | Exit code `0` (zero formatting diffs) |
| **Strict Static Typing** | `.\.venv\Scripts\mypy.exe --strict openstudio` | Exit code `0` (zero errors; overrides restricted to `reportlab.*`, `pypdfium2.*`) |
| **Headless Isolation** | `.\.venv\Scripts\pytest.exe tests/test_headless_isolation.py` | Zero `PySide6` / Qt / GUI imports in `openstudio/` AST or `sys.modules` |
| **Canvas 1080p Render SLA** | `.\.venv\Scripts\pytest.exe tests/test_canvas.py -k sla` | `1920x1080` multi-layer + effect render `< 150 ms` |
| **Document Render SLA** | `.\.venv\Scripts\pytest.exe tests/test_document.py -k sla` | 2-page `A4` vector PDF + 144-DPI PNG rasterization `< 400 ms` |
| **Live IPC Broadcast SLA** | `.\.venv\Scripts\pytest.exe tests/test_desktop_ipc.py` | Connected broadcast `< 50 ms`; disconnected fast-fail `< 5 ms` |
| **Schema Sync Gate** | `.\.venv\Scripts\python.exe -m agent_kit.generate_schemas` | Valid `canvas_api.json` & `document_api.json` matching live signatures |
| **Self-Repair & Recipes** | `.\.venv\Scripts\pytest.exe agent_kit/evals/test_self_repair.py` + 3 recipes | 100% closed-loop exception recovery + artifact generation in `workspace/` |

---

## 3. Stage-by-Stage Engineering Plan

### Phase 0: Environment Bootstrap, Packaging, Specifications & Typed Module Stubs

#### Goal & Scope
Establish the reproducible local Python 3.11+ virtual environment (`.venv`), Git repository hygiene, `pyproject.toml` dependency and toolchain configuration, system specifications and guides, and the complete typed `.py` package skeleton across `openstudio/`, `desktop_app/`, `agent_kit/`, and `tests/` so that static analysis gates pass from commit zero.

#### Exact Files Created / Modified
- **Repository & Build Configuration**:
  - `.gitignore`
  - `pyproject.toml`
  - `workspace/.gitkeep`
  - `agent_kit/schemas/.gitkeep`
- **System Specifications & AI Control Documentation**:
  - `REQUIREMENTS.md`
  - `ARCHITECTURE.md`
  - `IMPLEMENTATION_PLAN.md`
  - `AGENTS.md`
- **Typed Python Stubs**:
  - `openstudio/__init__.py`
  - `openstudio/core/__init__.py`, `openstudio/core/errors.py`, `openstudio/core/geometry.py`, `openstudio/core/fonts.py`, `openstudio/core/protocols.py`, `openstudio/core/graph.py`, `openstudio/core/ipc.py`, `openstudio/core/session.py`
  - `openstudio/canvas/__init__.py`, `openstudio/canvas/project.py`, `openstudio/canvas/layers.py`, `openstudio/canvas/effects.py`, `openstudio/canvas/renderer.py`
  - `openstudio/document/__init__.py`, `openstudio/document/doc.py`, `openstudio/document/blocks.py`, `openstudio/document/layout.py`, `openstudio/document/exporter.py`
  - `desktop_app/__init__.py`, `desktop_app/main.py`, `desktop_app/ws_client.py`
  - `agent_kit/__init__.py`, `agent_kit/generate_schemas.py`, `agent_kit/recipes/01_launch_banner.py`, `agent_kit/recipes/02_executive_report.py`, `agent_kit/recipes/03_cross_app_deck.py`, `agent_kit/evals/test_self_repair.py`
  - `tests/__init__.py`, `tests/test_core_geometry.py`, `tests/test_core_transactions.py`, `tests/test_canvas.py`, `tests/test_document.py`, `tests/test_cross_app.py`, `tests/test_headless_isolation.py`, `tests/test_desktop_ipc.py`

#### Detailed Engineering Tasks & Edge Cases Tested
1. **Git & Workspace Hygiene**: Initialize repository (`git init`) and configure `.gitignore` to exclude `.venv/`, `__pycache__/`, `*.pyc`, `.mypy_cache/`, `.ruff_cache/`, `.pytest_cache/`, `build/`, `dist/`, `*.egg-info/`, and generated artifacts under `workspace/*` while preserving `workspace/.gitkeep`.
2. **Packaging & Toolchain Configuration (`pyproject.toml`)**:
   - Configure `setuptools` backend discovering `openstudio*`, `desktop_app*`, and `agent_kit*` for `requires-python = ">=3.11"`.
   - Pin core headless dependencies: `pillow>=10.4.0`, `numpy>=1.26.0`, `reportlab>=4.2.0`, `pypdfium2>=4.30.0`, `websockets>=13.0`, `pydantic>=2.8.0`.
   - Isolate GUI dependencies strictly inside `[project.optional-dependencies]` under `desktop = ["PySide6>=6.7.0"]` and dev tooling under `dev = ["pytest>=8.3.0", "pytest-asyncio>=0.24.0", "ruff>=0.7.0", "mypy>=1.13.0"]`.
   - Configure `[tool.ruff]` (`line-length = 100`, `target-version = "py311"`, lint rules `["E", "F", "I", "UP", "B", "SIM", "D"]`, `pydocstyle` convention `"numpy"`), `[tool.mypy]` (`strict = true`, `warn_unreachable = true`, narrow `ignore_missing_imports = true` override strictly for `reportlab.*` and `pypdfium2.*`), and `[tool.pytest.ini_options]` (`testpaths = ["tests", "agent_kit/evals"]`, `asyncio_mode = "auto"`).
3. **Virtual Environment Installation**: Provision `.venv` and install editable package with `.[dev,desktop]`.
4. **Canonical Public API Surface Stubbing**: Author all public classes, enums, protocols, and method signatures with `from __future__ import annotations`, complete NumPy docstrings (`Parameters`, `Returns`, `Raises`), and canonical top-level re-exports in `openstudio/__init__.py`.
5. **Edge Cases**: Verify that importing `openstudio` and every submodule succeeds with zero `PySide6` import side effects and zero circular imports between `openstudio.canvas` and `openstudio.document` (decoupled via `openstudio.core.protocols.RenderableCanvas`).

#### Verification Gate Commands & Exit Criteria
```powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\mypy.exe --strict openstudio
.\.venv\Scripts\python.exe -c "import sys, openstudio; assert 'PySide6' not in sys.modules"
```
- **Exit Criteria**: All four commands return exit code `0` with zero warnings or errors.

---

### Phase 1: Headless Core Foundation (`openstudio.core`)

#### Goal & Scope
Implement the deterministic mathematical, typographic, transactional, error-reporting, and non-blocking WebSocket IPC backbone in `openstudio.core`. Every higher-level operation in `Canvas` and `Document` relies on these primitives for coordinate solving, cross-OS font metric parity, copy-on-write rollback safety, and compiler-style diagnostics.

#### Exact Files Created / Modified
- `openstudio/core/errors.py`
- `openstudio/core/geometry.py`
- `openstudio/core/fonts.py`
- `openstudio/core/protocols.py`
- `openstudio/core/graph.py`
- `openstudio/core/ipc.py`
- `openstudio/core/session.py`
- `openstudio/core/__init__.py`
- `openstudio/__init__.py`
- `tests/test_core_geometry.py`
- `tests/test_core_transactions.py`
- `tests/test_headless_isolation.py`

#### Detailed Engineering Tasks & Edge Cases Tested
1. **Compiler-Style Exception Hierarchy (`errors.py`)**:
   - Implement `OpenStudioError(message, *, code, suggestion=None, details=None)` formatting multi-line diagnostic messages containing the error code (`OS-E001`..`OS-E201`), exact geometric/metric violation, and a concrete Python remediation call.
   - Implement concrete subclasses with typed attributes and `details` dictionaries:
     - `SpatialBoundsError`: `layer_id`, `layer_bounds`, `canvas_bounds`, exact positive overflow deltas (`overflow_left`, `overflow_top`, `overflow_right`, `overflow_bottom`).
     - `LayerOverlapError`: `layer_a_id`, `layer_b_id`, `intersection_rect`, `overlap_area`.
     - `ContrastError`: `layer_id`, `measured_ratio`, `min_ratio`, `foreground_color`, `background_color`, `recommended_color`.
     - `LayoutOverflowError`: `page_index`, `block_id`, `overflow_pt`, `available_height`, `required_height`.
     - `LayerNotFoundError`: `layer_id`, `available_ids`.
     - `InvalidTransactionError`: nested transaction violation or invalid mutation context details.
2. **Unified 2D Geometry & 9-Point Anchor Math (`geometry.py`)**:
   - Implement frozen `Rect(x, y, width, height)` validating non-negative `width`/`height`, derived properties (`left`, `top`, `right`, `bottom`, `center_x`, `center_y`, `area`), `translate(dx, dy)`, `inflate(pad)`, `contains(other)`, `intersects(other)`, `intersection(other) -> Rect | None`, and `overflow_deltas(container, padding=0.0) -> dict[str, float]`.
   - Implement `Padding(top, right, bottom, left)` with `Padding.from_value( Padding | float | tuple )`.
   - Implement 9-point `Anchor` `StrEnum` (`TOP_LEFT`, `TOP_CENTER`, `TOP_RIGHT`, `CENTER_LEFT`, `CENTER`, `CENTER_RIGHT`, `BOTTOM_LEFT`, `BOTTOM_CENTER`, `BOTTOM_RIGHT`), `align_rect(subject, target, anchor, *, offset_x=0.0, offset_y=0.0, margin=0.0) -> Rect`, and relative directional solvers (`place_below_rect`, `place_above_rect`, `place_right_of_rect`, `place_left_of_rect`) supporting `gap` and cross-axis alignment (`"left"`, `"center"`, `"right"` or `"top"`, `"center"`, `"bottom"`).
   - **Edge Cases Tested**: Collinear touching edges (`rect_a.right == rect_b.left` or `rect_a.bottom == rect_b.top`) must return `intersects() == False` (`place_below(..., gap=0.0)` must never trigger a false overlap); zero-area rects; negative coordinates; non-zero `margin` inward shift on perimeter anchors vs `Anchor.CENTER` (where symmetric margin leaves center invariant while offset shifts `(offset_x, offset_y)`).
3. **Cross-OS Deterministic Font Registry (`fonts.py`)**:
   - Implement `FontStyle` (`REGULAR`, `BOLD`, `ITALIC`, `BOLD_ITALIC`) and `FontRegistry` locating ReportLab's bundled Bitstream Vera `.ttf` font files (`Vera.ttf`, `VeraBd.ttf`, `VeraIt.ttf`, `VeraBI.ttf`, `VeraMono.ttf`, `VeraSe.ttf`) directly on disk.
   - Provide unified loaders for `Pillow` (`ImageFont.FreeTypeFont`) and idempotent `ReportLab` `TTFont` registration, plus deterministic greedy word-wrapping and multi-line bounding-box measurement (`measure_multiline_text`) handling explicit `\n` breaks, empty strings, single ultra-long unbroken tokens, and custom `line_height` multipliers.
4. **Versioned State Graph & Copy-on-Write Transactions (`graph.py`)**:
   - Implement `VersionedStateGraph[StateT]`, `TransactionRecord`, and `StateDiff`.
   - Capture an isolated copy-on-write snapshot before entering `with transaction(label=...)`:
     - On normal block completion, invoke registered post-transaction validators (e.g., bounds/overlap or layout overflow).
     - If any validator or user statement inside the `with` block raises an exception, atomically restore the exact pre-transaction snapshot and version counter (zero partial residue) before propagating the exception.
     - On commit, increment `version`, compute `StateDiff` (`added`, `modified`, `removed` keys/entities), append `TransactionRecord`, and trigger post-commit hooks.
   - **Edge Cases Tested**: Nested `with proj.transaction():` raising `InvalidTransactionError` while preserving outer state; consecutive failed + succeeded transactions maintaining strictly monotonic committed versions; mutating returned dictionaries from `inspect_state()` never mutating internal state.
5. **Non-Blocking IPC & Session Coordinator (`ipc.py`, `session.py`)**:
   - Implement `ViewportEvent` Pydantic model and `IPCBroadcaster` publishing over `ws://127.0.0.1:8765` with `< 5 ms` non-blocking fast-fail timeout when no viewport is listening.
   - Implement `Session(host="127.0.0.1", port=8765, *, enable_ipc=True)` with `.register(obj)`, `.inspect_state() -> dict[str, Any]`, and `.close() -> None`.
6. **Headless Isolation Suite (`tests/test_headless_isolation.py`)**:
   - Parse the AST of every `.py` file under `openstudio/` to forbid `import PySide6`, `from PySide6 ...`, `PyQt5`, `PyQt6`, `tkinter`, or `wx`, and assert `'PySide6' not in sys.modules` at runtime.

#### Verification Gate Commands & Exit Criteria
```powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\mypy.exe --strict openstudio
.\.venv\Scripts\pytest.exe tests/test_core_geometry.py tests/test_core_transactions.py tests/test_headless_isolation.py -v
```
- **Exit Criteria**: 100% pass rate on all geometry, transaction rollback, font determinism, and AST/runtime headless isolation tests; zero `ruff` or `mypy --strict` diagnostics.

---

### Phase 2: `openstudio.canvas` — 2D Layer Compositor, Effects, Relative Anchoring & Spatial Assertions

#### Goal & Scope
Implement the deterministic 2D raster and vector scene compositor (`Canvas`) powered by `Pillow` and vectorized `NumPy` math. Support shapes, multi-line typography, fitted raster images, drop shadows, color adjustments, blend modes, declarative relative layout without coordinate guessing, spatial/WCAG assertions, and sub-150ms 1080p export.

#### Exact Files Created / Modified
- `openstudio/canvas/effects.py`
- `openstudio/canvas/layers.py`
- `openstudio/canvas/renderer.py`
- `openstudio/canvas/project.py`
- `openstudio/canvas/__init__.py`
- `tests/test_canvas.py`

#### Detailed Engineering Tasks & Edge Cases Tested
1. **Effects & Vectorized Blend Modes (`effects.py`)**:
   - Implement `BlendMode` (`NORMAL`, `MULTIPLY`, `SCREEN`, `OVERLAY`), `DropShadow(offset_x, offset_y, blur_radius, color, opacity)`, and `ColorAdjustment(brightness, contrast, saturation)`.
   - Implement float32 `[0.0, 1.0]` NumPy Porter-Duff source-over compositing combined with separable blend formulas (`B_multiply = Cb * Cs`, `B_screen = 1 - (1 - Cb)*(1 - Cs)`, `B_overlay = piecewise(Cb, Cs)`), Gaussian blur shadow generation (`ImageFilter.GaussianBlur`), and `ImageEnhance` color adjustments.
2. **Typed Layer Models (`layers.py`)**:
   - `ShapeLayer`: `rect` (with optional `corner_radius`), `ellipse`, `circle`, `polygon`, and `line` (via `points`), `fill`, `stroke`, `stroke_width`, `opacity`, `blend_mode`, `shadow`, `adjustment`, `z_index`.
   - `TextLayer`: Compute deterministic `width` and `height` immediately upon creation and on `update_layer` via `FontRegistry`, honoring `font_family`, `font_style`, `font_size`, `max_width`, `line_height`, and `text_align` (`"left"`, `"center"`, `"right"`).
   - `ImageLayer`: Normalize inputs from `PIL.Image.Image`, `NDArray[np.uint8]` (2D grayscale, 3-channel RGB, or 4-channel RGBA), `Path`, or `str` path; support `"contain"`, `"cover"`, and `"fill"` resize modes, aspect-ratio inference when only one of `width` or `height` is provided, and anti-aliased `corner_radius` alpha masks.
3. **Deterministic RGBA Renderer (`renderer.py`)**:
   - Sort layers deterministically by `(z_index, insertion_index)` and composite onto the parsed hex/RGBA canvas background.
   - Expose `render_image() -> Image.Image`, `render_array() -> NDArray[np.uint8]` (`shape == (H, W, 4)`, `dtype == uint8`), and `export_png(path) -> Path` (creating parent directories automatically).
4. **Canvas Controller, Relative Layout & Spatial Assertions (`project.py`)**:
   - Implement exact canonical `Canvas` methods:
     - `.transaction(label="canvas_edit", *, validate_bounds=None, forbid_text_overlap=False)` (defaulting `validate_bounds` to `self.strict_bounds` when `None`).
     - `.add_shape(...)`, `.add_text(...)`, `.add_image(...)`, `.get_layer(...)`, `.update_layer(...)`, `.remove_layer(...)`, `.reorder_layer(...)`.
     - `.align_to(...)`, `.place_below(...)`, `.place_above(...)`, `.place_right_of(...)`, `.place_left_of(...)` supporting `"canvas"` or any `layer_id` as reference.
     - `.assert_within_bounds(padding=0.0)` -> raises `SpatialBoundsError` on violation.
     - `.assert_no_overlaps(layer_ids=None, *, only_text=False)` -> checks all pairs (or specified subset / `TextLayer`-only subset) and raises `LayerOverlapError` on positive-area intersection.
     - `.assert_contrast(layer_id, *, min_ratio=4.5) -> float` -> renders only layers strictly below `layer_id` cropped to `layer.bounds`, computes mean effective background relative luminance and WCAG 2.1 contrast ratio `(max(L1, L2) + 0.05) / (min(L1, L2) + 0.05)`, returning the ratio or raising `ContrastError` with a tested high-contrast hex recommendation (`#FFFFFF` or `#0F172A`).
     - `.inspect_state() -> dict[str, Any]` returning complete JSON-serializable scene tree.
5. **Edge Cases Tested (`tests/test_canvas.py`)**:
   - Automatic transaction rollback when `strict_bounds=True` and a newly placed layer overflows the right/bottom edge by even `1 px`, verifying the offending layer is completely absent post-exception.
   - `forbid_text_overlap=True` catching colliding `TextLayer`s while permitting a `TextLayer` placed over a background `ShapeLayer` card.
   - WCAG contrast check accurately detecting low-contrast dark text over a dark card placed over a white canvas (compositing intermediate layers, not merely checking `canvas.background`).
   - Updating `TextLayer.text` or `font_size` via `update_layer()` automatically updating `layer.bounds.width` and `layer.bounds.height`.
   - Performance benchmark test verifying a 1920x1080 scene with shapes, shadows, blended overlays, and multi-line text renders in `< 150 ms`.

#### Verification Gate Commands & Exit Criteria
```powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\mypy.exe --strict openstudio
.\.venv\Scripts\pytest.exe tests/test_canvas.py -v
```
- **Exit Criteria**: All `test_canvas.py` unit, assertion, rollback, and `< 150 ms` 1080p SLA tests pass; `ruff` and `mypy --strict` exit `0`.

---

### Phase 3: `openstudio.document` & Zero-Copy Cross-App Embedding

#### Goal & Scope
Implement the multi-page `Document` composition engine supporting `A4`, `LETTER`, and `16:9` widescreen deck presets, a custom Two-Pass Deterministic Box-Model Layout Solver, structured blocks (`Heading`, `Paragraph`, `BulletList`, `Grid`, `Table`, `Spacer`, `Divider`), zero-copy in-memory `CanvasEmbed`, vector PDF generation via `ReportLab`, and `pypdfium2` page rasterization within the `< 400 ms` SLA.

#### Exact Files Created / Modified
- `openstudio/document/blocks.py`
- `openstudio/document/layout.py`
- `openstudio/document/exporter.py`
- `openstudio/document/doc.py`
- `openstudio/document/__init__.py`
- `tests/test_document.py`
- `tests/test_cross_app.py`

#### Detailed Engineering Tasks & Edge Cases Tested
1. **Page Presets & Structured Block AST (`blocks.py`)**:
   - Implement `PageSize` (`A4`: `595.28 x 841.89 pt`, `LETTER`: `612.0 x 792.0 pt`, `16:9` / `SLIDE_16_9`: `960.0 x 540.0 pt`) and `Page(index, width, height, margins, background, blocks)`.
   - Implement typed `Block` models: `Heading` (levels 1–4 mapped to deterministic font sizes & bold TTF metrics), `Paragraph`, `BulletList`, `Grid` (accepting `list[Block]` and `columns: int | list[float]`, `gap`), `Table` (`headers`, `rows`, `col_widths`, `header_bg`, `header_fg`, `zebra_bg`, `font_size`, `cell_padding`), `CanvasEmbed` (typed against `RenderableCanvas` protocol), `Spacer`, and `Divider`.
2. **Two-Pass Deterministic Box-Model Layout Solver (`layout.py`)**:
   - **Pass 1 (Measurement)**: Resolve printable content box `(x = margins.left, width = page.width - margins.left - margins.right)`. Compute exact wrapped text lines and vertical heights for every block using `FontRegistry`. For `Grid`, partition available width across `columns` (`total_width - gap * (n - 1)`) either equally (`int`) or proportionally/explicitly (`list[float]`), recursively measure child blocks inside each column cell, and set row height to the tallest column cell. For `Table`, measure wrapped text per cell across columns and sum row heights (`max_cell_lines * line_height + 2 * cell_padding`). For `CanvasEmbed`, preserve `canvas.width / canvas.height` aspect ratio when scaling to target `width` or `height` (defaulting to content width if neither specified, clamped cleanly if auto-fitted) plus optional caption line height.
   - **Pass 2 (Pagination & Placement)**: Flow blocks top-to-bottom tracking `cursor_y`. Smart `auto_paginate` resolution: when `auto_paginate is None`, default to `True` for document presets (`A4`, `LETTER`) and `False` for fixed presentation slides (`16:9`). When `cursor_y + block_height > printable_bottom`:
     - If `auto_paginate=True` and `block_height <= printable_height`, allocate an implicit continuation page and place the block at the top margin.
     - If `auto_paginate=False` (or a single indivisible block exceeds an entire blank page's printable height), raise `LayoutOverflowError` reporting `page_index`, `block_id`, exact `overflow_pt`, and actionable remediation options.
3. **Vector PDF & In-Memory Raster Exporter (`exporter.py`)**:
   - Render solved layout boxes onto `reportlab.pdfgen.canvas.Canvas` backed by an `io.BytesIO` buffer (`render_pdf_bytes() -> bytes`, `export_pdf(path) -> Path`), flipping top-down Y coordinates (`pdf_y = page_height - (box.y + box.height)`) and using registered Bitstream Vera TTF fonts.
   - **Zero-Copy `CanvasEmbed`**: Invoke `canvas.render_image()` directly in memory and pass via `reportlab.lib.utils.ImageReader` into `drawImage(..., mask='auto')`—writing **zero temporary files** to disk.
   - Rasterize generated PDF bytes in-memory using `pypdfium2.PdfDocument(pdf_bytes)` at configurable `dpi` (default `144`) to produce `render_pages_images() -> list[Image.Image]`, `render_pages_arrays() -> list[NDArray[np.uint8]]`, and `export_pages_png(output_dir, *, prefix="page", dpi=144) -> list[Path]`.
4. **Document Controller & Inspection (`doc.py`)**:
   - Implement exact canonical `Document` methods including `.transaction(label="document_edit", *, validate_layout=True)`, all `.add_*` builders, `.verify_layout()`, export methods, and `.inspect_state() -> dict[str, Any]` (exposing solved per-page block coordinates and remaining vertical capacity in points).
5. **Edge Cases Tested (`tests/test_document.py`, `tests/test_cross_app.py`)**:
   - `16:9` slide deck overflow raising `LayoutOverflowError` with exact `overflow_pt > 0` and rolling back the overflowing block inside `with doc.transaction():`.
   - Multi-page `A4` report automatically paginating 40+ paragraphs/table rows across pages without clipping.
   - Zero-disk-I/O audit on `doc.add_canvas_embed(canvas)`: verify no temp files are created during `render_pdf_bytes()` / `render_pages_images()`, and verify that mutating `canvas` before exporting `doc` updates the embedded chart live.
   - Acyclic import verification confirming `openstudio.document` never imports `openstudio.canvas`.
   - Performance SLA benchmark verifying a 2-page `A4` document (headings, paragraphs, bullet list, 2-col grid, table) renders both vector PDF bytes and 144-DPI page PNG images in `< 400 ms`.

#### Verification Gate Commands & Exit Criteria
```powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\mypy.exe --strict openstudio
.\.venv\Scripts\pytest.exe tests/test_document.py tests/test_cross_app.py -v
```
- **Exit Criteria**: All `Document`, layout solver, zero-copy `CanvasEmbed`, and `< 400 ms` SLA tests pass; `ruff` and `mypy --strict` exit `0`.

---

### Phase 4: Read-Only Live Viewport (`desktop_app`) & Real-Time WebSocket IPC

#### Goal & Scope
Implement the optional, strictly decoupled `PySide6` desktop observer (`desktop_app`) listening on `ws://127.0.0.1:8765`. Human operators can watch AI scripts construct `Canvas` graphics and multi-page `Document` layouts live—complete with scene/block bounding-box trees and transaction diffs—while headless execution remains 100% independent when the app is closed.

#### Exact Files Created / Modified
- `desktop_app/ws_client.py`
- `desktop_app/main.py`
- `desktop_app/__init__.py`
- `tests/test_desktop_ipc.py`

#### Detailed Engineering Tasks & Edge Cases Tested
1. **Asynchronous WebSocket Viewport Hub (`ws_client.py`)**:
   - Host the persistent local WebSocket server/hub on `ws://127.0.0.1:8765` inside a managed background `asyncio` thread so multiple short-lived agent Python scripts can connect, publish `ViewportEvent` JSON envelopes on transaction commits, and disconnect cleanly.
   - Decode `ViewportEvent` snapshots (`target_id`, `target_kind`, `version`, `transaction_label`, `state_snapshot`, `state_diff`, base64 PNG preview frames) and marshal updates safely onto the Qt UI thread via `QObject` `Signal`s.
2. **Read-Only PySide6 Observer UI (`main.py`)**:
   - Build `OpenStudioViewportWindow` (`QMainWindow`) with a clean dark studio theme:
     - **Center Canvas / Page Preview**: High-DPI scaled raster preview (`QLabel` / `QScrollArea` with zoom-to-fit and Prev/Next page selector for multi-page `Document` targets).
     - **Left Scene / Document Tree (`QTreeWidget`)**: Hierarchical view of active `Session` targets, layers (`ShapeLayer`, `TextLayer`, `ImageLayer`), or pages & blocks with live `(x, y, w, h)` coordinates.
     - **Right Transaction & Diff Feed (`QListWidget` / `QPlainTextEdit`)**: Monotonic commit history showing `version`, `transaction_label`, and `StateDiff` (`added`, `modified`, `removed` IDs).
     - **Strict Read-Only Enforcement**: Zero drag handles, property editors, or back-channel mutation messages—Python scripts remain the sole source of truth.
   - Provide `main()` CLI entrypoint (`python -m desktop_app.main`) supporting `--host`, `--port`, and `--auto-close-ms` (for automated smoke testing).
3. **Edge Cases Tested (`tests/test_desktop_ipc.py`)**:
   - End-to-end WebSocket IPC test: start `ViewportServer` / `ws_client` hub, bind a `Session`, commit transactions on both a `Canvas` and a `Document`, assert received `ViewportEvent` payloads match `inspect_state()` and contain valid PNG preview bytes within `< 50 ms` broadcast latency.
   - Rolled-back transaction silence: assert failed `with canvas.transaction():` blocks do **not** emit corrupted or intermediate `ViewportEvent` frames to the viewport.
   - Disconnected resilience: stop the WebSocket hub and run `Canvas` + `Document` transactions with `Session(enable_ipc=True)`, verifying zero exceptions and `< 5 ms` fast-fail overhead.
   - Offscreen Qt UI smoke test (`QT_QPA_PLATFORM=offscreen`): instantiate `OpenStudioViewportWindow`, feed live `ViewportEvent` payloads for both `"canvas"` and `"document"` targets, and assert tree items, page count, and pixmap dimensions update accurately.
   - Re-verify `tests/test_headless_isolation.py` to confirm zero reverse dependencies from `openstudio` onto `desktop_app` or `PySide6`.

#### Verification Gate Commands & Exit Criteria
```powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\mypy.exe --strict openstudio
$env:QT_QPA_PLATFORM="offscreen"; .\.venv\Scripts\pytest.exe tests/test_desktop_ipc.py tests/test_headless_isolation.py -v
```
- **Exit Criteria**: WebSocket round-trip `< 50 ms`, offscreen `PySide6` widget ingestion, and strict headless isolation tests all pass; `ruff` and `mypy --strict` exit `0`.

---

### Phase 5: `agent_kit` — Schema Introspection, Self-Repair Evals, Golden Recipes & Final Sign-Off

#### Goal & Scope
Deliver the AI-agent enablement suite (`agent_kit`): automated JSON Schema generation from Python type annotations and NumPy docstrings, an automated closed-loop self-repair benchmark proving LLMs can programmatically recover from every OpenStudio exception, and three flagship golden recipes generating publication-grade outputs in `workspace/`.

#### Exact Files Created / Modified
- `agent_kit/generate_schemas.py`
- `agent_kit/schemas/canvas_api.json`
- `agent_kit/schemas/document_api.json`
- `agent_kit/recipes/01_launch_banner.py`
- `agent_kit/recipes/02_executive_report.py`
- `agent_kit/recipes/03_cross_app_deck.py`
- `agent_kit/evals/test_self_repair.py`

#### Detailed Engineering Tasks & Edge Cases Tested
1. **Introspective JSON Schema Generator (`agent_kit/generate_schemas.py`)**:
   - Introspect `Canvas` (plus `Session`, `Anchor`, `BlendMode`, `FontStyle`, `DropShadow`, `ColorAdjustment`, `Rect`) and `Document` (plus `PageSize`, `Padding`, `Heading`, `Paragraph`, `BulletList`, `Grid`, `Table`, `CanvasEmbed`, `Spacer`, `Divider`) using `inspect.signature`, `typing.get_type_hints`, and a structured NumPy docstring parser (`Summary`, `Parameters`, `Returns`, `Raises`, `Examples`).
   - Emit deterministic, pretty-printed (`indent=2`, sorted keys/methods) tool-calling schemas to `agent_kit/schemas/canvas_api.json` and `agent_kit/schemas/document_api.json`.
   - Support `--check` CLI flag verifying committed JSON schemas match live Python code byte-for-byte.
2. **Closed-Loop Agent Self-Repair Evaluation Suite (`agent_kit/evals/test_self_repair.py`)**:
   - Programmatically test the full **Fault -> Atomic Rollback -> Diagnostic Parse -> Self-Repair -> Clean Render** loop across all 6 canonical exceptions:
     1. `SpatialBoundsError`: Oversized/off-canvas badge triggers rollback -> agent reads `err.details["overflow_right"]` / `err.suggestion` -> re-runs transaction with `align_to(..., Anchor.TOP_RIGHT, margin=48)` -> passes `assert_within_bounds()`.
     2. `LayerOverlapError`: Two manually positioned `TextLayer`s collide -> agent catches `LayerOverlapError`, reads colliding `layer_a_id`/`layer_b_id` -> repairs using `place_below(subtitle.id, title.id, gap=16.0)` -> passes `assert_no_overlaps(only_text=True)`.
     3. `ContrastError`: Slate text `#475569` over dark hero card `#0F172A` fails `assert_contrast(..., min_ratio=4.5)` -> agent reads `err.details["recommended_color"]` (`"#FFFFFF"`) -> repairs via `update_layer(text_id, color=recommended)` -> achieves contrast ratio `> 15.0`.
     4. `LayoutOverflowError`: Overloaded `16:9` slide fails `doc.transaction(validate_layout=True)` and rolls back -> agent reads `err.details["overflow_pt"]` -> adds a new slide via `doc.add_page()` (or tightens spacing/font size) -> passes `doc.verify_layout()`.
     5. `LayerNotFoundError`: Typo in `layer_id` -> agent inspects `err.details["available_ids"]` (or `canvas.inspect_state()`) -> selects valid target ID and succeeds.
     6. `InvalidTransactionError`: Accidental nested `with canvas.transaction():` -> agent flattens mutations into a single atomic `with canvas.transaction():` block while confirming outer state remained uncorrupted.
   - Include schema completeness assertions confirming every public method on `Canvas` and `Document` appears in `canvas_api.json` and `document_api.json` with parameter types, defaults, and descriptions.
3. **Three End-to-End Golden Recipes (`agent_kit/recipes/`)**:
   - `01_launch_banner.py`: Generates `workspace/01_launch_banner.png` (`1920x1080`) featuring dark modern hero card, accented pill badge, multi-line headline & subcopy, feature callout cards positioned strictly via `align_to`, `place_below`, and `place_right_of`, `DropShadow`, blended accent glow, passing `assert_within_bounds(padding=40)`, `assert_no_overlaps(only_text=True)`, and `assert_contrast(..., min_ratio=4.5)`.
   - `02_executive_report.py`: Generates `workspace/02_executive_report.pdf` and `workspace/02_executive_report_pages/page_*.png` (`A4`) featuring executive header, KPI summary `Grid`, bulleted strategic highlights, multi-row quarterly metrics `Table`, and `Divider`s, passing `verify_layout()`.
   - `03_cross_app_deck.py`: Generates `workspace/03_cross_app_deck.pdf` and `workspace/03_cross_app_deck_pages/slide_*.png` (`16:9`) combining multi-slide `Document` typography/grids with live in-memory `Canvas` visual charts/diagrams embedded zero-copy via `doc.add_canvas_embed(canvas)`, passing all spatial, contrast, and layout assertions.

#### Verification Gate Commands & Exit Criteria (Final Release Sign-Off)
```powershell
# 1. Regenerate and verify JSON tool schemas
.\.venv\Scripts\python.exe -m agent_kit.generate_schemas
.\.venv\Scripts\python.exe -m agent_kit.generate_schemas --check

# 2. Static analysis, formatting, and strict typing gates
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\mypy.exe --strict openstudio

# 3. Full automated test & evaluation suite (unit + cross-app + SLAs + headless isolation + IPC + self-repair)
$env:QT_QPA_PLATFORM="offscreen"; .\.venv\Scripts\pytest.exe -v

# 4. Execute all three golden recipes end-to-end
.\.venv\Scripts\python.exe agent_kit/recipes/01_launch_banner.py
.\.venv\Scripts\python.exe agent_kit/recipes/02_executive_report.py
.\.venv\Scripts\python.exe agent_kit/recipes/03_cross_app_deck.py
```
- **Final Exit Criteria**:
  1. `ruff check .`, `ruff format --check .`, and `mypy --strict openstudio` all exit `0`.
  2. `pytest -v` passes 100% of tests across `tests/` and `agent_kit/evals/` with zero skipped critical gates.
  3. All performance SLAs (`< 150 ms` 1080p `Canvas`, `< 400 ms` 2-page `Document` PDF+PNG, `< 50 ms` IPC broadcast) and zero-`PySide6` headless isolation assertions pass.
  4. `agent_kit/schemas/canvas_api.json` and `agent_kit/schemas/document_api.json` are generated and schema-validated.
  5. All three golden recipes exit `0` and write verified, non-empty PNG and PDF deliverables to `workspace/`.


---

## 4. Completion Status (Phases 0 through 26 — ALL COMPLETED)

All 26 phases of **OpenStudio (`openstudio-ai` v1.0.0)** have been implemented, verified against strict CI gates (`ruff`, `mypy --strict`, `generate_schemas --verify`, `pytest`), and committed on `master`:

| Phases | Scope | Status |
| :--- | :--- | :---: |
| **Phases 0–5** | Core SDK (`geometry`, `fonts`, `graph`, `errors`, `ipc`, `session`), `Canvas`, `Document`, `desktop_app`, `agent_kit` | **COMPLETED** |
| **Phases 6–10** | Undo/redo, `.osproj`, gradients/transforms, native `Chart`/`Callout`/Markdown, MCP server & CLI, `Timeline`, benchmark harness | **COMPLETED** |
| **Phases 11–14** | `BrandTheme`, `GroupLayer`, `fit_text_to_box`, SVG export, `.docx` export, smart pagination/ToC/slots, H.264 `.mp4`, `Camera2D`, kinetic captions | **COMPLETED** |
| **Phases 15–18** | `FlexContainer`, `RichTextLayer`, `PathLayer`, `Document.from_docx`, `MetricStrip`, footnotes/links, sequential audio-muxed `Timeline`, bidirectional `desktop_app` co-editing | **COMPLETED** |
| **Phases 19–22** | AST `SafeScriptExecutor` sandbox (`OS-E601`), `init-mcp`, `RenderCache`, custom fonts + `OS-E005`, cross-page paragraph splitting, `preflight_audit()`, Apache-2.0 `openstudio-ai` v1.0.0 & CI | **COMPLETED** |
| **Phases 23–26** | Rust PyO3+Rayon accelerator (`rust_core/`) + NumPy fallback, `VectorPath` booleans & pure-math drawing, Photoshop `AdjustmentLayer`/16 blend modes/`LayerStyle`/`ClippingMask`, Canva `SmartPalette`/`add_collage_grid`, Recipes `01`–`07`, 24-task benchmark, `README.md` & `USERMANUAL.md` | **COMPLETED** |
