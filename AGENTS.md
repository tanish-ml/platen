# AGENTS.md — OpenStudio v3.0 AI Control Manual

Welcome, Coding Agent. **OpenStudio v3.0 (`openstudio-design`)** is **The Headless, Deterministic Design Compiler for AI Agents** (Python 3.11+). You do **not** click buttons, drag mice, or rely on a GUI to design graphics, reports, or videos—**Python code is the source of truth**, and the Spatial Compiler (`SpatialAST`, transactional `canvas.auto_fix(max_passes=3)`, exact-delta `OS-E001`–`OS-E008`, `OS-E101`, `OS-E201`, `OS-E301`–`OS-E302`, `OS-E601`–`OS-E603`, and aesthetic lint `OS-W201`–`OS-W205`) acts as your eyes and ruler.

### 3-Tier Progressive Workflow (Always Start at the Highest Applicable Tier)
1. **Tier 1 (v3.0 `plan_design` + `Scene.from_spec` + `<os-*>` HTML Bridge + `auto_fix`):** Call `plan_design(intent, medium="poster")` to get a multi-parent `Style`, active `Design Directive`, and top 3 CI-verified Taste Cookbook idioms in one call—then compose with `Scene.from_spec(...)` (12 semantic blocks) or `HtmlBlock` using inline `<os-icon>`, `<os-motif>` (36 offline SVG motifs), `<os-boolean>`, `<os-shader>`, `<os-chart>` (vector SVG), `<os-math>`, and `<os-image>` tags (or `render_and_audit(..., auto_fix=True)` via MCP), and let `canvas.auto_fix(max_passes=3)` self-heal mechanical contrast/bounds/overlap defects locally.
2. **Tier 2 (Native `typst-py` PDF / Vector SVG Charts / Choreographed `openstudio.motion` / `reformat()`):** Export publication-grade PDFs with `doc.export_pdf(..., backend="typst")` (offline vendored `mitex 0.2.8` + native vector SVG charts), build analytical `LineChart.from_df(..., band_low=..., band_high=..., secondary_y=...)` and `FacetGrid` small multiples, animate with `openstudio.motion` (`spring`, `cubic_bezier`, `stagger_children`, `reveal_lines`, `wipe_transition`, `beat_locked_end_card`), and reflow across aspect ratios via `reformat(..., targets=("1:1", "16:9", "9:16", "A4"))`.
3. **Tier 3 (Raw Procedural / Vector / Timeline / Visual QA):** Use `openstudio.advanced` (`VectorPath` booleans, Voronoi/L-systems, `CurvesAdjustment`, `Timeline` keyframes), `render_contact_sheet()`, `diff_visual()`, and advisory `verify_visual()` (capped at 1 pass, skips offline).

Read this manual end-to-end before writing or modifying any OpenStudio script. Every signature, workflow rule, and self-repair pattern you need is self-contained below.

---

### `<os-*>` HTML-Native Tag Quick-Reference
Inside any `HtmlBlock`, use these 7 offline tags (full list via `tag_schema_summary()` or `plan_design()`):

| Tag | Key Attributes | Example |
| :--- | :--- | :--- |
| `<os-icon>` | `name`, `size`, `color`, `stroke-width` (40+ offline icons; unknown names emit `OS-W206`) | `<os-icon name="trending-down" size="20" />` |
| `<os-motif>` | `kind` (36 SVG motifs), `width`, `height`, `opacity`, `blend`, `role` (`backdrop`/`foreground`/`frame`) | `<os-motif kind="orbital_rings" width="360" height="360" opacity="0.24" role="backdrop" />` |
| `<os-illustration>` | `kind` (22 multi-layered SVG hero illustrations), `width`, `height`, `seed`, `detail` (`low`/`medium`/`high`), `accent` | `<os-illustration kind="black_hole_lensing" width="480" height="360" detail="medium" />` |
| `<os-boolean>` | `op` (`subtract`/`intersect`/`union`/`xor`), `shapes`, `width`, `height`, `fill`, `stroke` | `<os-boolean op="subtract" shapes="circle+circle" width="120" height="120" />` |
| `<os-shader>` | `kind` (`grain`/`scanlines`/`risograph`/`halftone`), `opacity`, `blend`, `seed` | `<os-shader kind="grain" opacity="0.18" blend="multiply" />` |
| `<os-chart>` | `type` (`line`/`bar`/`area`/`donut`/`confusion`), `title`, `data` or inner JSON, `y-auto`, `clamp-zero` | `<os-chart type="line" title="Latency" y-auto="true">{"x":["Q1","Q2"],"ms":[120,74]}</os-chart>` |
| `<os-math>` | `display` (`block`/`inline`), `font-size`, `color`, inner LaTeX | `<os-math>E = mc^2</os-math>` |
| `<os-image>` | `src` (jailed `workspace/` or `packs/`), `width`, `height`, `fit`, `radius` | `<os-image src="workspace/photo.png" width="420" height="280" fit="cover" />` |

---

## 1. Core Mental Model

OpenStudio replaces fragile GUI automation with two composable, deterministic headless engines coordinated by an optional live telemetry `Session`:

1. **`Canvas` (`openstudio.canvas`) — 2D Raster & Vector Scene Compositor**:
   - Use `Canvas` for marketing banners, hero graphics, diagrams, charts, social cards, and thumbnails (`1920x1080`, `1200x630`, custom pixel dimensions).
   - **Golden Rule #1 — NEVER Guess Pixel `(x, y)` Coordinates**: LLMs hallucinate font pixel widths and heights. Instead, create layers at default `(0, 0)` (preferably with explicit semantic `id="hero_title"` names) and position them deterministically relative to `"canvas"` or sibling layers using `.align_to()`, `.place_below()`, `.place_above()`, `.place_right_of()`, and `.place_left_of()`.
2. **`Document` (`openstudio.document`) — Multi-Page Box-Model Layout & Vector PDF Engine**:
   - Use `Document` for `A4` / `LETTER` executive reports, technical whitepapers (`auto_paginate=True`), and `16:9` widescreen presentation slide decks (`auto_paginate=False`).
   - Blocks (`Heading`, `Paragraph`, `BulletList`, `Grid`, `Table`, `CanvasEmbed`, `Spacer`, `Divider`) flow automatically through a Two-Pass Deterministic Box-Model Layout Solver using cross-OS Bitstream Vera TrueType font metrics.
3. **Atomic Copy-on-Write Transactions (`with proj.transaction():`)**:
   - **Golden Rule #2 — Always Mutate Inside a Transaction**: Wrap scene and document edits inside `with canvas.transaction(...):` or `with doc.transaction(...):`.
   - Before entering the block, OpenStudio takes a copy-on-write state snapshot. When exiting, it automatically validates spatial bounds, optional text-overlap rules, or page layout capacity. If **any** exception is raised, OpenStudio **atomically rolls back** to the exact pre-transaction state—leaving zero broken or partial layers behind—and broadcasts clean commits over WebSocket (`ws://127.0.0.1:8765`) if a human has `desktop_app` open.
4. **Zero-Copy Cross-App Embedding (`doc.add_canvas_embed(canvas)`)**:
   - **Golden Rule #3 — Never Write Temp Files Between `Canvas` and `Document`**: Pass a live `Canvas` object directly to `doc.add_canvas_embed(canvas, caption="...")`. `Document` renders the `Canvas` RGBA buffer directly in memory into the vector PDF and rasterized page previews with zero temporary disk I/O.

```mermaid
flowchart LR
    Inspect["1. Inspect State & JSON Schemas"] --> Transact["2. Mutate Inside with proj.transaction():"]
    Transact --> Assert["3. Spatial/WCAG Assertions & PNG/PDF Render"]
    Assert -->|Compiler-Style Error + Auto-Rollback| Repair["Apply Exact Programmatic Fix"]
    Repair --> Transact
    Assert -->|All Assertions Green| Critique["4. Visual PNG + inspect_state() Self-Critique"]
```

---

## 2. Mandatory 4-Step Execution Loop

Whenever you create or edit a graphic, report, or slide deck in OpenStudio, execute these **4 mandatory steps in order**:

### Step 1: Inspect State & API Schemas
- If discovering parameters or defaults, inspect the machine-readable tool schemas generated directly from OpenStudio's live type annotations and NumPy docstrings:
  - `agent_kit/schemas/canvas_api.json`
  - `agent_kit/schemas/document_api.json`
  - (Regenerate anytime via `.\.venv\Scripts\python.exe -m agent_kit.generate_schemas`.)
- If modifying an existing `Canvas`, `Document`, or `Session`, call `proj.inspect_state()` first and inspect existing layer/block IDs, `(x, y, width, height)` bounding boxes, canvas dimensions, or remaining vertical page space before mutating anything:
  ```python
  import json

  print(json.dumps(proj.inspect_state(), indent=2))
  ```

### Step 2: Write Transactional Python Script
- Group coherent edits inside `with canvas.transaction(label="...", validate_bounds=True, forbid_text_overlap=True):` or `with doc.transaction(label="...", validate_layout=True):`.
- Assign human-readable `id="..."` strings (`id="card_bg"`, `id="headline"`, `id="cta_badge"`) so relational calls (`place_below("subcopy", "headline", gap=16)`) and error diagnostics remain crystal clear.
- Never nest one `with proj.transaction():` inside another on the same object (doing so raises `InvalidTransactionError`).

### Step 3: Run Spatial Assertions & Render Preview
- Before declaring victory, enforce programmatic quality gates:
  - **On `Canvas`**:
    1. `canvas.assert_within_bounds(padding=32.0)` — guarantees every layer sits safely inside the frame with breathing room.
    2. `canvas.assert_no_overlaps(only_text=True)` (or `layer_ids=[...]` for non-overlapping cards/badges) — guarantees zero colliding typography.
    3. `canvas.assert_contrast(text_layer.id, min_ratio=4.5)` — guarantees WCAG AA legibility (`>= 4.5:1` normal text, `>= 3.0:1` large display text) against the actual composited pixels underneath that text layer.
    4. `canvas.export_png("workspace/preview.png")` — renders the final lossless PNG.
  - **On `Document`**:
    1. `doc.verify_layout()` — runs the Two-Pass Box-Model Solver to confirm zero page/slide overflows.
    2. `doc.export_pdf("workspace/output.pdf")` — exports publication-grade vector PDF.
    3. `doc.export_pages_png("workspace/pages", prefix="page", dpi=144)` — rasterizes every PDF page via `pypdfium2` into crisp PNGs for visual inspection.

### Step 4: Visual & Structural Self-Critique
- Inspect **both**:
  1. **Structural JSON (`proj.inspect_state()`)**: Check layer/block `bounds` (`x`, `y`, `width`, `height`), alignment symmetry, visual hierarchy (heading font size > body font size), and remaining page whitespace.
  2. **Rendered Raster Output (`workspace/*.png`)**: If you have multimodal image viewing (`read_file` on the exported `.png`), visually inspect the rendered PNGs for aesthetic balance, margin rhythm, caption clarity, and visual polish. If anything looks cramped or off-balance, run one more `with proj.transaction():` refinement pass.

---

## 3. Complete Quick-Reference API Signatures & Runnable Idioms

### 3.1 Canonical Top-Level Imports

Import all public types directly from `openstudio`:

```python
from openstudio import (
    Anchor,
    BlendMode,
    BulletList,
    Canvas,
    CanvasEmbed,
    ColorAdjustment,
    ContrastError,
    Divider,
    Document,
    DropShadow,
    FontStyle,
    Grid,
    Heading,
    ImageLayer,
    InvalidTransactionError,
    LayerNotFoundError,
    LayerOverlapError,
    LayoutOverflowError,
    OpenStudioError,
    Padding,
    Page,
    PageSize,
    Paragraph,
    Rect,
    Session,
    ShapeLayer,
    Spacer,
    SpatialBoundsError,
    Table,
    TextLayer,
)
```

> **Environment Execution Note (Windows PowerShell)**: Always execute scripts using the workspace virtual environment interpreter:
> ```powershell
> .\.venv\Scripts\python.exe your_script.py
> ```

---

### 3.2 `Session` — Workspace Coordinator & Non-Blocking Live IPC

`Session` tracks multiple `Canvas` and `Document` objects and streams real-time snapshots over WebSocket (`ws://127.0.0.1:8765`) whenever a transaction commits. If the optional `desktop_app` viewer is **not** running, `Session` degrades gracefully in `< 5 ms` without raising errors.

#### Canonical Signatures
```python
Session(
    host: str = "127.0.0.1",
    port: int = 8765,
    *,
    enable_ipc: bool = True,
)
session.register(obj: Canvas | Document) -> Canvas | Document
session.inspect_state() -> dict[str, Any]
session.close() -> None
```

#### Runnable Idiom
```python
from openstudio import Canvas, Document, Session

session = Session(enable_ipc=True)
try:
    banner = Canvas(width=1200, height=630, background="#0F172A", id="hero_canvas", session=session)
    report = Document(size="A4", title="Q4 Launch Summary", id="q4_doc", session=session)
    snapshot = session.inspect_state()
finally:
    session.close()
```

---

### 3.3 `Canvas`, Layers, Effects, Anchors & Assertions

#### Canonical `Canvas` Signatures
```python
Canvas(
    width: int = 1920,
    height: int = 1080,
    background: str = "#FFFFFF",
    *,
    id: str | None = None,
    session: Session | None = None,
    strict_bounds: bool = True,
)

# Atomic transaction context manager
canvas.transaction(
    label: str = "canvas_edit",
    *,
    validate_bounds: bool | None = None,
    forbid_text_overlap: bool = False,
)

# Layer creation
canvas.add_shape(
    shape_kind: str = "rect",           # "rect" | "ellipse" | "circle" | "polygon" | "line"
    *,
    x: float = 0.0,
    y: float = 0.0,
    width: float = 100.0,
    height: float = 100.0,
    fill: str | None = "#3B82F6",
    stroke: str | None = None,
    stroke_width: float = 0.0,
    corner_radius: float = 0.0,
    points: list[tuple[float, float]] | None = None,
    opacity: float = 1.0,
    blend_mode: BlendMode | str = BlendMode.NORMAL,
    shadow: DropShadow | None = None,
    adjustment: ColorAdjustment | None = None,
    z_index: int | None = None,
    id: str | None = None,
) -> ShapeLayer

canvas.add_text(
    text: str,
    *,
    x: float = 0.0,
    y: float = 0.0,
    font_family: str = "sans",          # "sans" | "serif" | "mono"
    font_style: FontStyle | str = FontStyle.REGULAR,
    font_size: int = 32,
    color: str = "#0F172A",
    max_width: float | None = None,
    line_height: float = 1.25,
    text_align: str = "left",           # "left" | "center" | "right"
    opacity: float = 1.0,
    blend_mode: BlendMode | str = BlendMode.NORMAL,
    shadow: DropShadow | None = None,
    z_index: int | None = None,
    id: str | None = None,
) -> TextLayer

canvas.add_image(
    source: Image.Image | NDArray[np.uint8] | Path | str,
    *,
    x: float = 0.0,
    y: float = 0.0,
    width: float | None = None,
    height: float | None = None,
    fit: str = "contain",               # "contain" | "cover" | "fill"
    corner_radius: float = 0.0,
    opacity: float = 1.0,
    blend_mode: BlendMode | str = BlendMode.NORMAL,
    shadow: DropShadow | None = None,
    adjustment: ColorAdjustment | None = None,
    z_index: int | None = None,
    id: str | None = None,
) -> ImageLayer

# Layer lookup, mutation & z-order
canvas.get_layer(layer_id: str) -> Layer
canvas.update_layer(layer_id: str, **changes: Any) -> Layer
canvas.remove_layer(layer_id: str) -> None
canvas.reorder_layer(layer_id: str, z_index: int) -> Layer

# Declarative relative anchoring & directional placement
canvas.align_to(
    layer_id: str,
    target: str = "canvas",
    anchor: Anchor | str = Anchor.CENTER,
    *,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
    margin: float = 0.0,
) -> Rect

canvas.place_below(layer_id: str, reference_id: str, *, gap: float = 16.0, align: str = "left") -> Rect
canvas.place_above(layer_id: str, reference_id: str, *, gap: float = 16.0, align: str = "left") -> Rect
canvas.place_right_of(layer_id: str, reference_id: str, *, gap: float = 16.0, align: str = "top") -> Rect
canvas.place_left_of(layer_id: str, reference_id: str, *, gap: float = 16.0, align: str = "top") -> Rect

# Spatial & WCAG contrast assertions
canvas.assert_within_bounds(padding: float = 0.0) -> None
canvas.assert_no_overlaps(layer_ids: list[str] | None = None, *, only_text: bool = False) -> None
canvas.assert_contrast(layer_id: str, *, min_ratio: float = 4.5) -> float

# Rendering, export & state inspection
canvas.render_image() -> Image.Image
canvas.render_array() -> NDArray[np.uint8]
canvas.export_png(path: str | Path) -> Path
canvas.inspect_state() -> dict[str, Any]
```

#### Enums & Effect Value Objects
- **`Anchor`**: `Anchor.TOP_LEFT`, `Anchor.TOP_CENTER`, `Anchor.TOP_RIGHT`, `Anchor.CENTER_LEFT`, `Anchor.CENTER`, `Anchor.CENTER_RIGHT`, `Anchor.BOTTOM_LEFT`, `Anchor.BOTTOM_CENTER`, `Anchor.BOTTOM_RIGHT`.
- **`BlendMode`**: `BlendMode.NORMAL`, `BlendMode.MULTIPLY`, `BlendMode.SCREEN`, `BlendMode.OVERLAY`.
- **`FontStyle`**: `FontStyle.REGULAR`, `FontStyle.BOLD`, `FontStyle.ITALIC`, `FontStyle.BOLD_ITALIC`.
- **`DropShadow`**: `DropShadow(offset_x: float = 0.0, offset_y: float = 8.0, blur_radius: float = 16.0, color: str = "#000000", opacity: float = 0.25)`.
- **`ColorAdjustment`**: `ColorAdjustment(brightness: float = 1.0, contrast: float = 1.0, saturation: float = 1.0)`.
- **Cross-Axis `align` Argument**:
  - For `place_below` / `place_above`: `align` accepts `"left"` (default), `"center"`, or `"right"`.
  - For `place_right_of` / `place_left_of`: `align` accepts `"top"` (default), `"center"`, or `"bottom"`.

#### Runnable `Canvas` Idiom (Zero Hardcoded Coordinates)
```python
from openstudio import Anchor, BlendMode, Canvas, DropShadow, FontStyle

canvas = Canvas(width=1920, height=1080, background="#0B1120", id="launch_banner")

with canvas.transaction(label="build_hero_card", validate_bounds=True, forbid_text_overlap=True):
    card = canvas.add_shape(
        "rect",
        width=1600,
        height=840,
        fill="#1E293B",
        stroke="#334155",
        stroke_width=2.0,
        corner_radius=32.0,
        shadow=DropShadow(offset_x=0.0, offset_y=20.0, blur_radius=40.0, color="#000000", opacity=0.45),
        id="hero_card",
    )
    canvas.align_to(card.id, target="canvas", anchor=Anchor.CENTER)

    glow = canvas.add_shape(
        "ellipse",
        width=520,
        height=520,
        fill="#38BDF8",
        opacity=0.18,
        blend_mode=BlendMode.SCREEN,
        id="accent_glow",
    )
    canvas.align_to(glow.id, target=card.id, anchor=Anchor.TOP_RIGHT, margin=48.0)

    badge = canvas.add_text(
        "OPENSTUDIO 1.0 RELEASE",
        font_family="mono",
        font_style=FontStyle.BOLD,
        font_size=22,
        color="#38BDF8",
        id="eyebrow_badge",
    )
    canvas.align_to(badge.id, target=card.id, anchor=Anchor.TOP_LEFT, margin=96.0)

    title = canvas.add_text(
        "Headless Design & Document Engineering for AI Agents",
        font_family="sans",
        font_style=FontStyle.BOLD,
        font_size=68,
        color="#F8FAFC",
        max_width=1100.0,
        line_height=1.18,
        id="hero_title",
    )
    canvas.place_below(title.id, badge.id, gap=24.0, align="left")

    subtitle = canvas.add_text(
        "Deterministic 2D compositing, WCAG contrast verification, and zero-copy vector PDF export.",
        font_family="sans",
        font_size=30,
        color="#CBD5E1",
        max_width=1020.0,
        line_height=1.4,
        id="hero_subtitle",
    )
    canvas.place_below(subtitle.id, title.id, gap=24.0, align="left")

# Mandatory quality verification + export
canvas.assert_within_bounds(padding=40.0)
canvas.assert_no_overlaps(only_text=True)
canvas.assert_contrast("eyebrow_badge", min_ratio=4.5)
canvas.assert_contrast("hero_title", min_ratio=4.5)
canvas.assert_contrast("hero_subtitle", min_ratio=4.5)
canvas.export_png("workspace/hero_preview.png")
```

---

### 3.4 `Document`, Blocks, `Grid`, `Table` & Zero-Copy `CanvasEmbed`

#### Canonical `Document` Signatures
```python
Document(
    size: str | PageSize = "A4",        # "A4" | "LETTER" | "16:9" (or PageSize enum)
    margins: Padding | float = 48.0,
    *,
    title: str = "Untitled Document",
    auto_paginate: bool | None = None,  # Defaults: True for A4/LETTER, False for 16:9 slides
    id: str | None = None,
    session: Session | None = None,
)

# Atomic transaction context manager
doc.transaction(
    label: str = "document_edit",
    *,
    validate_layout: bool = True,
)

# Page & Block builders
doc.add_page(background: str = "#FFFFFF") -> Page

doc.add_heading(
    text: str,
    *,
    level: int = 1,                     # 1..4
    color: str = "#0F172A",
    align: str = "left",                # "left" | "center" | "right"
    space_after: float = 12.0,
    id: str | None = None,
) -> Heading

doc.add_paragraph(
    text: str,
    *,
    font_size: float = 11.0,
    line_height: float = 1.45,
    color: str = "#334155",
    align: str = "left",
    space_after: float = 10.0,
    id: str | None = None,
) -> Paragraph

doc.add_bullet_list(
    items: list[str],
    *,
    font_size: float = 11.0,
    color: str = "#334155",
    indent: float = 18.0,
    item_gap: float = 6.0,
    space_after: float = 12.0,
    id: str | None = None,
) -> BulletList

doc.add_grid(
    blocks: list[Block],
    *,
    columns: int | list[float] = 2,
    gap: float = 16.0,
    space_after: float = 14.0,
    id: str | None = None,
) -> Grid

doc.add_table(
    headers: list[str],
    rows: list[list[str]],
    *,
    col_widths: list[float] | None = None,
    header_bg: str = "#1E293B",
    header_fg: str = "#FFFFFF",
    zebra_bg: str = "#F8FAFC",
    font_size: float = 10.0,
    cell_padding: float = 8.0,
    space_after: float = 14.0,
    id: str | None = None,
) -> Table

doc.add_canvas_embed(
    canvas: RenderableCanvas,
    *,
    width: float | None = None,
    height: float | None = None,
    caption: str | None = None,
    align: str = "center",
    space_after: float = 14.0,
    id: str | None = None,
) -> CanvasEmbed

doc.add_spacer(height: float = 16.0, *, id: str | None = None) -> Spacer
doc.add_divider(*, thickness: float = 1.0, color: str = "#CBD5E1", space_after: float = 12.0, id: str | None = None) -> Divider

# Layout verification, export & state inspection
doc.verify_layout() -> None
doc.render_pdf_bytes() -> bytes
doc.export_pdf(path: str | Path) -> Path
doc.render_pages_images(*, dpi: int = 144) -> list[Image.Image]
doc.render_pages_arrays(*, dpi: int = 144) -> list[NDArray[np.uint8]]
doc.export_pages_png(output_dir: str | Path, *, prefix: str = "page", dpi: int = 144) -> list[Path]
doc.inspect_state() -> dict[str, Any]
```

> **Important `add_grid` Rule**: Pass direct `Block` value instances (`Paragraph(...)`, `Heading(...)`, `BulletList(...)`, `Table(...)`, `CanvasEmbed(...)`) inside `blocks=[...]` when calling `doc.add_grid(blocks=[...])`. Do **not** call `doc.add_paragraph(...)` inside `doc.add_grid(blocks=[doc.add_paragraph(...)])`, because `doc.add_*` appends the block directly to the current page flow as well!

#### Runnable Multi-Block `Document` + Zero-Copy `CanvasEmbed` Idiom
```python
from openstudio import Anchor, Canvas, Document, FontStyle, Paragraph

# 1. Build an in-memory chart on a Canvas (zero disk files)
chart = Canvas(width=1200, height=420, background="#0F172A", id="kpi_chart")
with chart.transaction(label="draw_kpi_chart", validate_bounds=True, forbid_text_overlap=True):
    chart_title = chart.add_text(
        "Quarterly Latency Reduction (ms)",
        font_style=FontStyle.BOLD,
        font_size=30,
        color="#F8FAFC",
        id="chart_title",
    )
    chart.align_to(chart_title.id, target="canvas", anchor=Anchor.TOP_LEFT, margin=36.0)

    bar_q1 = chart.add_shape("rect", width=260, height=160, fill="#38BDF8", corner_radius=10.0, id="bar_q1")
    chart.place_below(bar_q1.id, chart_title.id, gap=36.0, align="left")

    bar_q2 = chart.add_shape("rect", width=260, height=110, fill="#22C55E", corner_radius=10.0, id="bar_q2")
    chart.place_right_of(bar_q2.id, bar_q1.id, gap=32.0, align="bottom")

chart.assert_within_bounds(padding=24.0)
chart.assert_contrast("chart_title", min_ratio=4.5)

# 2. Compose an A4 Executive Report embedding the live Canvas directly in memory
doc = Document(size="A4", margins=48.0, title="Q4 Engineering Report")

with doc.transaction(label="populate_report", validate_layout=True):
    doc.add_heading("Q4 Architecture & Performance Summary", level=1)
    doc.add_paragraph(
        "All headless rendering pipelines achieved deterministic cross-platform typography "
        "and surpassed sub-150ms compositing targets."
    )
    doc.add_divider()

    # Multi-column Grid constructed with standalone Block objects
    doc.add_grid(
        blocks=[
            Paragraph("Canvas Render P95: 42 ms at 1920x1080 RGBA with Gaussian shadows.", font_size=10.5),
            Paragraph("Document PDF+PNG P95: 165 ms across 2-page vector + 144-DPI raster export.", font_size=10.5),
        ],
        columns=2,
        gap=20.0,
    )

    doc.add_bullet_list(
        [
            "Zero PySide6 or X11/Wayland display server dependencies in openstudio core.",
            "Atomic copy-on-write state rollback on bounds, overlap, contrast, or overflow errors.",
        ]
    )

    # Zero-copy in-memory CanvasEmbed (no intermediate PNG saved to disk!)
    doc.add_canvas_embed(
        chart,
        width=480.0,
        caption="Figure 1: P95 Render Latency Trajectory (Live Embedded Canvas)",
        align="center",
    )

    doc.add_table(
        headers=["Subsystem", "Target SLA", "Measured", "Status"],
        rows=[
            ["Canvas 1080p Compositor", "< 150 ms", "42 ms", "PASS"],
            ["Document 2-Page PDF + PNG", "< 400 ms", "165 ms", "PASS"],
            ["WebSocket IPC Broadcast", "< 50 ms", "6 ms", "PASS"],
        ],
    )

doc.verify_layout()
doc.export_pdf("workspace/q4_report.pdf")
doc.export_pages_png("workspace/q4_report_pages", prefix="page", dpi=144)
```

---

### 3.5 `Timeline` — Motion Graphics, `Camera2D`, `Caption` & Audio

#### Canonical `Timeline` Signatures
```python
Timeline(width=1280, height=720, fps=30, background="#0F172A", *, theme=None, id=None, session=None)
with timeline.transaction(label="edit", validate_overlaps=True, validate_sync=False): ...
timeline.add_track(track_id: str, *, z_index: int | None = None) -> Track
timeline.add_clip(
    track_id, source, *, start=0.0, duration=1.0,
    x=0.0, y=0.0, opacity=1.0, scale=1.0, rotation=0.0,
    transition_in=None, id=None,
) -> Clip  # x/y/opacity/scale/rotation accept floats or list[Keyframe]
track.append_clip(source, duration: float, *, transition=None, overlap_transition=0.0, id=None) -> Clip
track.add_pause(seconds: float) -> float
AnimatedHtmlClip(markup, *, duration=3.0, style=None, css_vars_fn=None, beat_times=(), quantize_steps=None)
timeline.camera.add_keyframe(t: float, *, x=0.0, y=0.0, zoom=1.0, rotation=0.0, easing="ease_in_out")
timeline.add_captions(captions: list[Caption], *, style="pill_dark" | "bold_outline" | "minimal")
timeline.add_audio_clip(AudioClip.tone(freq_hz=440.0, duration=1.0, start=0.0, gain_db=-8.0))
timeline.add_audio_cue(AudioCue(id="vo", start=0.0, duration=2.0, label="voiceover"))
timeline.assert_no_track_overlaps()           # raises TimelineOverlapError (OS-E301)
timeline.assert_audio_video_sync(tolerance=0.05)  # raises TimelineSyncError (OS-E302)
timeline.export_mp4("workspace/teaser.mp4")   # H.264 + AAC audio
timeline.export_gif("workspace/teaser.gif")
timeline.export_srt("workspace/teaser.srt")
```

#### Runnable `Timeline` Idiom
```python
from openstudio import AnimatedHtmlClip, AudioClip, Caption, Keyframe, Timeline

html_clip = AnimatedHtmlClip(
    "<div class='w-full h-full flex items-center justify-center font-heading text-2xl' "
    "style='transform: scale(calc(1 + 0.08 * var(--beat-pulse)));'>OPENSTUDIO v2.1</div>",
    duration=2.0,
    style="MidnightPro",
    beat_times=[0.0, 0.5, 1.0, 1.5],
    quantize_steps=16,
)

tl = Timeline(width=640, height=360, fps=24, background="#0B1120", id="teaser")
with tl.transaction("sequence", validate_sync=True):
    tl.add_clip(
        "main",
        html_clip,
        start=0.0,
        duration=2.0,
        opacity=[Keyframe(0.0, 0.0, "ease_out"), Keyframe(0.5, 1.0)],
        id="c1",
    )
    tl.camera.add_keyframe(0.0, zoom=1.0)
    tl.camera.add_keyframe(2.0, zoom=1.15, easing="ease_in_out")
    tl.add_captions([Caption(0.2, 1.8, "Headless Motion Engine", highlight_word="Motion")])
    tl.add_audio_clip(AudioClip.tone(freq_hz=528.0, duration=0.8, start=0.0, gain_db=-10.0))
tl.export_mp4("workspace/teaser.mp4")
```

---

### 3.6 Vector Paths, Pure-Math Art, Photoshop Adjustments & Canva Smart Design

#### Canonical Signatures & Runnable Idioms
```python
from openstudio import (
    BlendMode, Canvas, ConicGradient, CurvesAdjustment, GradientMapAdjustment,
    LayerStyle, OuterGlow, PatternFill, Rect, SmartPalette, StrokeOutline, VectorPath,
)

# 1. Canva SmartPalette (harmonies: "complementary"|"triadic"|"analogous"|"split_complementary")
theme = SmartPalette.from_seed("#38BDF8", harmony="triadic", dark_mode=True)
canvas = Canvas(width=800, height=500, theme=theme, id="studio_art")

# 2. VectorPath booleans (union/subtract/intersect/xor/offset), ConicGradient & Text-on-Path
ring = VectorPath.circle(400, 250, 110).subtract(VectorPath.circle(440, 230, 80))
arc = VectorPath().move_to(120, 140).quad_to(400, 30, 680, 140)

with canvas.transaction("vector_math_and_grade", validate_bounds=False):
    canvas.add_voronoi(12, palette=["#0F172A", "#1E293B"], bounds=Rect(0, 0, 800, 500), seed=42)
    canvas.add_vector_path(
        ring, closed=True,
        fill=ConicGradient(colors=("#38BDF8", "#A855F7", "#22C55E", "#38BDF8")),
        stroke="#F8FAFC", stroke_width=2.0, id="emblem",
    )
    # Pure-math curves (allowed fns: sin,cos,tan,exp,log,sqrt,abs,atan2,floor,ceil,min,max; consts: pi,e,tau)
    canvas.add_parametric_curve("sin(3*t)", "sin(4*t)", scale=100.0, center=(400, 250), id="knot")
    canvas.add_polar_curve("cos(5*theta)", scale=90.0, center=(160, 260), id="rose")
    canvas.add_lsystem("F", {"F": "F[+F]F[-F]F"}, iterations=3, step=9.0, start=(640, 440))
    canvas.add_text_on_path("OPENSTUDIO VECTOR", arc, font_size=24, color="#F8FAFC", id="curved")

    # Non-destructive Photoshop AdjustmentLayer (global or clip_to_layer_id="emblem") + LayerStyle
    canvas.add_adjustment_layer(
        GradientMapAdjustment("#0F172A", "#38BDF8"), clip_to_layer_id="emblem", opacity=0.4
    )
    canvas.add_adjustment_layer(CurvesAdjustment(rgb_points=((0, 0), (128, 165), (255, 255))))
    # ClippingMask: pass clip_to="mask_layer_id" on any ShapeLayer/ImageLayer/TextLayer
    # Auto-contrast pill: pass auto_contrast_pill=True on TextLayer over busy photos
    canvas.add_text("READABLE", x=40, y=420, font_size=28, color="#FFFFFF", auto_contrast_pill=True)
```

---

## 4. Exception Self-Repair Guide

OpenStudio exceptions all inherit from `OpenStudioError` and expose machine-actionable diagnostics (`err.code`, `err.details`, `err.suggestion`). Whenever an exception is raised inside `with proj.transaction():`, **the failed transaction has already rolled back cleanly**, so you can immediately apply the repair in a fresh transaction without cleaning up half-created layers or blocks.

### 4.1 Diagnostic & Remediation Lookup Table

| Exception Class | Trigger Condition | Key `err.details` Fields | Exact Programmatic Fix |
| :--- | :--- | :--- | :--- |
| **`SpatialBoundsError`** | A layer extends outside `[padding, width - padding] x [padding, height - padding]` during `assert_within_bounds()` or `canvas.transaction(validate_bounds=True)`. | `layer_id`, `layer_bounds`, `canvas_bounds`, `overflow_left`, `overflow_top`, `overflow_right`, `overflow_bottom` | Shrink `width`/`height` or wrap text via `max_width`, and reposition inside safe margins using `canvas.align_to(layer_id, target="canvas", anchor=..., margin=48.0)`. |
| **`LayerOverlapError`** | Two checked layers intersect with positive area (`dx > 0 and dy > 0`) during `assert_no_overlaps()` or `canvas.transaction(forbid_text_overlap=True)`. | `layer_a_id`, `layer_b_id`, `intersection_rect`, `overlap_area` | Replace manual `(x, y)` coordinates with `canvas.place_below(layer_b_id, layer_a_id, gap=16.0)` or `canvas.place_right_of(layer_b_id, layer_a_id, gap=16.0)`. |
| **`ContrastError`** | Foreground layer vs. composited underlying background falls below `min_ratio` (default `4.5`) in `canvas.assert_contrast()`. | `layer_id`, `measured_ratio`, `min_ratio`, `foreground_color`, `background_color`, `recommended_color` | Update text color to `err.details["recommended_color"]` (`"#FFFFFF"` on dark backgrounds, `"#0F172A"` on light backgrounds) via `canvas.update_layer(layer_id, color=...)`, or darken/lighten the backing card shape. |
| **`LayoutOverflowError`** | Blocks exceed printable page height (especially on fixed `size="16:9"` slides where `auto_paginate=False`, or an oversized block exceeding a full page) during `verify_layout()` or `doc.transaction(validate_layout=True)`. | `page_index`, `block_id`, `overflow_pt`, `available_height`, `required_height` | For `16:9` decks: call `doc.add_page()` to split content onto a new slide, reduce `CanvasEmbed` `height`/`width`, or tighten `font_size`/`space_after`. For reports: enable `auto_paginate=True`. |
| **`LayerNotFoundError`** (`OS-E004`) | Passing a nonexistent `layer_id` to `get_layer`, `update_layer`, `remove_layer`, `reorder_layer`, `align_to`, `place_*`, or `assert_contrast`. | `layer_id`, `available_ids` | Read `err.details["available_ids"]` or `[layer["id"] for layer in canvas.inspect_state()["layers"]]` and pass the exact existing ID. |
| **`UnsupportedGlyphError`** (`OS-E005`) | A `TextLayer` contains Unicode characters unsupported by the active font during `canvas.assert_glyphs_supported()`. | `layer_id`, `font_family`, `missing_chars` | Register a Unicode font via `FontRegistry.register_font("brand", "path/to/font.ttf")` or replace unsupported symbols with ASCII equivalents. |
| **`InvalidTransactionError`** (`OS-E201`) | Nesting `with proj.transaction():` or mutating a `locked=True` layer. | `active_label`, `attempted_label`, or `layer_id` | Keep one outer `with proj.transaction():` block; unlock locked layers via `canvas.update_layer(layer_id, locked=False)`. |
| **`TimelineOverlapError`** (`OS-E301`) | Two clips overlap on the same `Timeline` track or exceed `assert_duration_bounds(max_seconds)`. | `track_id`, `clip_a_id`, `clip_b_id`, `overlap_seconds` | Shift `clip_b` `start` to `>= clip_a.end`, use `track.append_clip(...)`, or place `clip_b` on a separate track. |
| **`TimelineSyncError`** (`OS-E302`) | An `AudioCue` ends past the video timeline duration + `tolerance` during `assert_audio_video_sync()`. | `cue_id`, `cue_end`, `video_duration`, `drift_seconds` | Trim `AudioCue.duration` to `<= video_duration - cue.start` or extend video clip durations. |
| **`SandboxSecurityError`** (`OS-E601`) | Sandboxed MCP script imports a banned module (`os`, `subprocess`, `socket`), calls `eval`/`exec`, escapes `workspace/`, or times out. | `line`, `module`/`symbol`, `path` | Remove banned imports/calls and write paths strictly inside `workspace/` using pre-imported SDK objects. |
| **`ValueError` (`SafeMathExpr` / `SmartPalette`)** | Invalid math function/AST node in `add_parametric_curve`/`add_polar_curve` or unknown `harmony` in `SmartPalette.from_seed()`. | Inline error message lists exact allowed functions/harmonies | Use only whitelisted math functions (`sin, cos, tan, exp, log, sqrt, abs, atan2, floor, ceil, min, max`) or valid harmonies (`"complementary"`, `"triadic"`, `"analogous"`, `"split_complementary"`). |

---

### 4.2 Before & After Self-Repair Code Examples

#### 1. Repairing `SpatialBoundsError`
```python
# BEFORE (Faulty: hardcoded x=1650 pushes a 400px badge 130px past a 1920px canvas)
try:
    with canvas.transaction(label="add_cta", validate_bounds=True):
        canvas.add_shape("rect", x=1650, y=60, width=400, height=72, fill="#2563EB", id="cta_box")
except SpatialBoundsError as err:
    # Transaction rolled back automatically; "cta_box" is not left dangling.
    print(err.details)  # -> {"layer_id": "cta_box", "overflow_right": 130.0, ...}

# AFTER (Fixed: anchor declaratively inside the top-right margin)
with canvas.transaction(label="add_cta_fixed", validate_bounds=True):
    cta = canvas.add_shape("rect", width=400, height=72, fill="#2563EB", corner_radius=16.0, id="cta_box")
    canvas.align_to(cta.id, target="canvas", anchor=Anchor.TOP_RIGHT, margin=48.0)
canvas.assert_within_bounds(padding=48.0)
```

#### 2. Repairing `LayerOverlapError`
```python
# BEFORE (Faulty: guessing y=140 causes multi-line wrapped headline to collide with subtitle)
try:
    with canvas.transaction(label="hero_copy", forbid_text_overlap=True):
        canvas.add_text(
            "A Multi-Line Display Headline That Wraps Taller Than Guessed",
            x=96,
            y=96,
            font_size=56,
            max_width=720,
            id="title",
        )
        canvas.add_text("Subtitle colliding at y=140", x=96, y=140, font_size=28, id="subtitle")
except LayerOverlapError as err:
    print(err.details)  # -> {"layer_a_id": "title", "layer_b_id": "subtitle", ...}

# AFTER (Fixed: let OpenStudio measure wrapped text bounds and place subtitle 20px below)
with canvas.transaction(label="hero_copy_fixed", forbid_text_overlap=True):
    title = canvas.add_text(
        "A Multi-Line Display Headline That Wraps Taller Than Guessed",
        x=96,
        y=96,
        font_size=56,
        max_width=720,
        id="title",
    )
    subtitle = canvas.add_text("Subtitle cleanly placed below wrapped headline", font_size=28, id="subtitle")
    canvas.place_below(subtitle.id, title.id, gap=20.0, align="left")
canvas.assert_no_overlaps(only_text=True)
```

#### 3. Repairing `ContrastError`
```python
# BEFORE (Faulty: dark slate #334155 text on a dark #0F172A card yields ~1.6:1 contrast)
dark_canvas = Canvas(width=800, height=400, background="#0F172A")
with dark_canvas.transaction(label="low_contrast_draft"):
    label = dark_canvas.add_text("Low-contrast caption", color="#334155", font_size=28, id="caption")
    dark_canvas.align_to(label.id, target="canvas", anchor=Anchor.CENTER)

try:
    dark_canvas.assert_contrast("caption", min_ratio=4.5)
except ContrastError as err:
    # AFTER (Fixed: apply recommended high-contrast foreground color inside a transaction)
    safe_hex = err.details.get("recommended_color", "#FFFFFF")
    with dark_canvas.transaction(label="fix_caption_contrast"):
        dark_canvas.update_layer("caption", color=safe_hex)

ratio = dark_canvas.assert_contrast("caption", min_ratio=4.5)  # -> >= 15.0
```

#### 4. Repairing `LayoutOverflowError`
```python
# BEFORE (Faulty: cramming a heading + 420pt chart onto a 16:9 slide [540pt tall - 96pt margins = 444pt])
deck = Document(size="16:9", margins=48.0, title="Product Review")
try:
    with deck.transaction(label="slide_1_overflow", validate_layout=True):
        deck.add_heading("Slide 1: Architecture Overview", level=1)
        deck.add_canvas_embed(chart, height=420.0, caption="Too tall for remaining slide height")
except LayoutOverflowError as err:
    # Rolled back automatically! Read exact overflow_pt to resize or split across slides.
    print(err.details)  # -> {"page_index": 0, "overflow_pt": ..., "available_height": ...}

# AFTER (Fixed: fit embed cleanly within slide budget or split detail onto Slide 2 via add_page())
with deck.transaction(label="slide_1_and_2_fixed", validate_layout=True):
    deck.add_heading("Slide 1: Architecture Overview", level=1)
    deck.add_canvas_embed(chart, height=280.0, caption="Fitted cleanly within 16:9 slide frame")

    deck.add_page()
    deck.add_heading("Slide 2: Key Takeaways", level=1)
    deck.add_bullet_list(["Zero layout overflow", "Crisp 16:9 vector & raster slide export"])
deck.verify_layout()
```

#### 5. Repairing `LayerNotFoundError`
```python
# BEFORE (Faulty: guessing an ID string that was never assigned)
try:
    canvas.update_layer("main_headline", color="#F8FAFC")
except LayerNotFoundError as err:
    # AFTER (Fixed: inspect available_ids from error details or canvas.inspect_state())
    valid_ids = err.details["available_ids"]
    if "title" in valid_ids:
        with canvas.transaction(label="update_existing_title"):
            canvas.update_layer("title", color="#F8FAFC")
```

#### 6. Repairing `InvalidTransactionError`
```python
# BEFORE (Faulty: helper opens a second nested transaction on the same Canvas)
def bad_add_footer(c: Canvas) -> None:
    with c.transaction(label="nested_footer"):  # Raises InvalidTransactionError when called inside outer tx!
        footer = c.add_text("openstudio.dev", font_size=20, color="#94A3B8", id="footer")
        c.align_to(footer.id, target="canvas", anchor=Anchor.BOTTOM_CENTER, margin=32.0)

# AFTER (Fixed: composable helpers mutate directly; caller owns the single atomic transaction boundary)
def add_footer(c: Canvas) -> None:
    footer = c.add_text("openstudio.dev", font_size=20, color="#94A3B8", id="footer")
    c.align_to(footer.id, target="canvas", anchor=Anchor.BOTTOM_CENTER, margin=32.0)

with canvas.transaction(label="compose_with_footer", validate_bounds=True):
    add_footer(canvas)
```


---

## 5. Advanced Capabilities Reference (Phases 6–26)

- **Time-Travel & Portable Projects (`Canvas` & `Document`):**
  - `.undo() -> bool`, `.redo() -> bool`, `.history() -> list[dict[str, Any]]`, `.diff_versions(v1, v2) -> StateDiff`.
  - `.save_project("workspace/scene.osproj")` and `Canvas.load_project(...)` / `Document.load_project(...)`.
- **`Canvas` Rich Styling & Group Layout:**
  - `LinearGradient(start_color, end_color, angle=0.0)` and `RadialGradient(inner_color, outer_color)` on `Canvas.background` and `ShapeLayer.fill`.
  - `rotation: float` (degrees), `scale: float`, `LayerFilter(gaussian_blur=..., sharpen=..., vignette=...)`, and `clip_shape="circle" | "ellipse" | "rounded_rect"`.
  - `canvas.distribute_horizontally(layer_ids, gap=..., bounds=...)`, `canvas.distribute_vertically(...)`, and `canvas.align_group(layer_ids, edge="left" | "center_x" | "right" | "top" | "center_y" | "bottom")`.
- **`Document` Analytics, Chrome & Markdown:**
  - `doc.add_chart(kind="bar" | "line" | "donut", labels=[...], series={...}, title=...)`
  - `doc.add_callout(title, body, variant="info" | "success" | "warning" | "accent")`
  - `doc.set_header(text, align="right")` and `doc.set_footer("Page {page} of {total}", align="center")`
  - `Document.from_markdown(md_text, size="A4")`
- **Production Design Systems, Publishing & Video (Phases 11–14):**
  - **`BrandTheme`**: Pass `theme="midnight_pro" | "editorial_light" | "swiss_grid" | "warm_studio"` (or a custom `BrandTheme`) to `Canvas`, `Document`, or `Timeline`.
  - **`Canvas` Production Engine**: `canvas.group_layers(layer_ids, id=...)` / `ungroup_layer(group_id)`, `canvas.fit_text_to_box(layer_id, max_width, max_height)`, `ImageLayer` `crop_rect` & `focal_point=(0.5, 0.5)`, `BlendMode.SOFT_LIGHT`/`HARD_LIGHT`/`DIFFERENCE`, `visible`/`locked` layer guards (`OS-E201`), `canvas.export_png(path, scale=2.0)`, and `canvas.export_svg(path)`.
  - **`Document` Publishing & Word**: `doc.export_docx(path)` (editable Microsoft Word), `Heading(..., keep_with_next=True)` orphan prevention, `Table(..., repeat_header=True)` multi-page table splitting, `doc.add_page_break()`, `doc.add_toc()` auto-numbered Table of Contents, and `doc.fill_slots({"key": "value", "chart": canvas_obj})` template hydration.
  - **`Timeline` Video, Camera & Captions**: `timeline.camera.add_keyframe(t, zoom=1.25, x=20, y=-10, rotation=2.0, easing="ease_in_out")`, `timeline.add_captions([Caption(start, end, text, highlight_word=...)], style="pill_dark" | "bold_outline" | "minimal")`, `timeline.export_srt(path)`, `timeline.add_audio_cue(AudioCue(...))` + `assert_audio_video_sync()` (`TimelineSyncError` `OS-E302`), and headless H.264 `timeline.export_mp4(path, crf=20, preset="medium")`.
  - **MCP Server Tools**: `execute_script`, `inspect_workspace`, `get_api_schema`, `list_recipes`, `export_artifact`, and `list_brand_themes`.
- **Competitive-Gap Production Capabilities (Phases 15–18):**
  - **`Canvas` Auto-Layout, Rich Text, Paths & Palette**: `canvas.add_flex_container(direction="row" | "column", gap=16.0, justify=..., align_items=..., wrap=True)` with automatic child reflow; `canvas.add_rich_text([TextSpan(...)])` for inline mixed styles/underlines/highlight pills; `canvas.add_path(points=..., bezier_segments=..., dash_pattern=..., arrow=ArrowHead(...))` in PNG & SVG; `canvas.extract_image_palette(layer_id, num_colors=5)` returning WCAG-sorted hex colors.
  - **`Document` Bidirectional Word & Publishing**: `Document.from_docx(path)` parses existing `.docx` files into an editable `Document` graph ready for `fill_slots()` and re-export; `doc.add_metric_strip([(label, value, delta), ...])`; `doc.add_footnote(ref_id, text)`; and clickable `link_url="https://..."` on `Paragraph` and `Callout` in both PDF and `.docx`.
  - **`Timeline` Choreography, Real Audio & Animated Widgets**: `track.append_clip(source, duration)` + `track.add_pause(seconds)` + `track.set_clip_duration(id, new_dur)` ripple scheduling; `AudioClip.tone(...)` / `AudioClip.from_wav(...)` mixed into H.264+AAC `.mp4` via `timeline.add_audio_clip(...)` + `timeline.render_waveform_canvas()`; `AnimatedCounterClip` & `AnimatedChartClip`; and `timeline.render_frames_parallel()`.
  - **Bidirectional Studio Workstation**: `desktop_app.main.OpenStudioViewportWindow` supports `attach_artifact()`, click-and-drag layer snapping, live property spinboxes (`X`, `Y`, `W`, `H`, `Opacity`, `Font Size`, `Color`), and `desktop_app.code_emitter.emit_python_code()` for 1-click runnable Python export.
- **Security Sandbox, Render Cache, Custom Fonts & Preflight Audit (Phases 19–22):**
  - **AST Execution Sandbox**: MCP `execute_script` runs inside `SafeScriptExecutor(SandboxPolicy)` blocking dangerous imports/builtins, enforcing a `workspace/` + `agent_kit/` path jail and wall-clock timeout (`SandboxSecurityError` `OS-E601`), with stateful LRU `session_id` sessions. Generate client configs via `openstudio init-mcp --client claude|gemini|cursor|generic [--write]`.
  - **Content-Addressed `RenderCache` & Universal Fonts**: `CanvasRenderer` and `Timeline` reuse unchanged layer/plate renders via SHA-256 `RenderCache`. Register custom `.ttf`/`.otf` fonts via `FontRegistry.register_font()` or `register_font_dir()` and verify glyph coverage via `canvas.assert_glyphs_supported()` (`UnsupportedGlyphError` `OS-E005`).
  - **Long-Document Flow & Preflight QA**: Tall `Paragraph` and `BulletList` blocks split cleanly across pages when `auto_paginate=True`; indivisible visual blocks honor `keep_together=True`; call `doc.preflight_audit()` to inspect `score` (`0..100`) and `OS-W101`–`OS-W105` publishing warnings before export.
- **Rust Native Accelerator, Pro Vector/Math Art & Photoshop/Canva Suite (Phases 23–26):**
  - **Rust Accelerator (`openstudio.core.accel`)**: Optional PyO3 + Rayon crate (`rust_core/`) accelerates all 16 Photoshop blend modes, tone LUTs, box blur, cubic Beziers, and polygon bounds with an automatic pure-NumPy fallback (`openstudio.accel_backend() -> "rust" | "numpy"`).
  - **Vector & Pure-Math Drawing**: `VectorPath` (`move_to`, `line_to`, `quad_to`, `cubic_to`, `arc_to`, `smooth_spline`, 2D booleans `union`/`subtract`/`intersect`/`xor`, `offset`), `ConicGradient`, `PatternFill`, `canvas.add_text_on_path()` (PNG & SVG `<textPath>`), and AST-sandboxed `SafeMathExpr` builders (`add_parametric_curve`, `add_polar_curve`, `add_implicit_contour`, `add_lsystem`, `add_voronoi`).
  - **Photoshop & Canva Compositing**: Non-destructive `AdjustmentLayer` (`CurvesAdjustment`, `LevelsAdjustment`, `HSLAdjustment`, `GradientMapAdjustment`, global or `clip_to_layer_id`), all 16 `BlendMode`s, `LayerStyle` (`DropShadow`, `InnerShadow`, `OuterGlow`, `StrokeOutline`), `ClippingMask` (`clip_to="target_id"`), `SmartPalette.from_seed()`, `canvas.add_collage_grid()`, and `TextLayer(auto_contrast_pill=True)`.
  - **Practical Guide**: See [USERMANUAL.md](USERMANUAL.md) for runnable end-to-end recipes across every capability.


---

## 6. Native MCP Server & Unified CLI

OpenStudio ships a built-in stdio **Model Context Protocol (MCP)** server and unified `openstudio` CLI:

```powershell
# Health check (verifies headless isolation, bundled TTFs, Canvas & Document)
.\.venv\Scripts\openstudio.exe doctor

# Execute any OpenStudio script or verify schemas
.\.venv\Scripts\openstudio.exe run agent_kit\recipes\01_launch_banner.py
.\.venv\Scripts\openstudio.exe schemas --verify

# Launch stdio MCP server (for Claude Desktop, Cursor, Gemini CLI, etc.)
.\.venv\Scripts\openstudio.exe mcp
```

Example MCP client JSON configuration:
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
