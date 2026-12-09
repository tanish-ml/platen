# OpenStudio — Software Requirements Specification (SRS)

| Metadata | Value |
| :--- | :--- |
| **Document ID** | `OS-SRS-001` |
| **Version** | `1.0.0` |
| **Target Runtime** | Python `>= 3.11` (Headless Core SDK + Optional PySide6 Live Viewport) |
| **Core Packages** | `openstudio` (`core`, `canvas`, `document`), `desktop_app`, `agent_kit` |
| **Quality Gates** | `mypy --strict`, `ruff check` (100-char, NumPy docstrings), `pytest` |

---

## 1. Executive Vision & Scope

### 1.1 Vision
Traditional creative and document productivity suites (raster/vector editors, slide tools, and desktop publishing engines) are architected exclusively around human-operated graphical user interfaces. When autonomous AI coding agents attempt to use GUI-driven software, they suffer from fragile screen-coordinate clicking, non-deterministic font substitution, opaque binary file formats, silent visual overlaps, and zero transactional rollback when a layout breaks.

**OpenStudio** reimagines creative and document authoring from first principles as an **AI-native, headless-first Python 3.11+ software engineering suite**. Instead of simulating mouse clicks or guessing raw pixel coordinates, an AI agent writes deterministic, type-checked Python scripts against two unified engines:

1. **`openstudio.canvas`** — A 2D raster/vector layer compositor (`Pillow` + `NumPy`) featuring declarative 9-point spatial anchoring (`align_to`, `place_below`, `place_right_of`), vectorized RGBA blend modes, non-destructive visual effects, and programmatic WCAG 2.1 accessibility and spatial assertions.
2. **`openstudio.document`** — A multi-page vector PDF and high-DPI raster layout engine (`ReportLab` + `pypdfium2`) powered by a custom **Two-Pass Deterministic Box-Model Layout Solver**, supporting structured typography, lists, multi-column grids, styled data tables, presentation decks (`16:9`), print presets (`A4`, `LETTER`), and zero-copy in-memory `Canvas` embedding (`doc.add_canvas_embed(canvas)`).

Every mutation executes inside an atomic copy-on-write transaction (`with proj.transaction():`) backed by a versioned state graph. When a spatial, contrast, or pagination invariant fails, OpenStudio automatically rolls back the project to its clean pre-transaction snapshot and raises a **compiler-style exception** containing exact pixel/point overflow deltas and copy-pasteable Python remediation calls. When a human operator wants to observe an agent working in real time, an optional read-only **PySide6 Live Viewport** (`desktop_app`) renders live previews, scene trees, and state diffs over non-blocking local WebSockets (`ws://127.0.0.1:8765`).

### 1.2 System Scope & Subsystem Boundaries

| Subsystem | Package / Path | Responsibility | GUI Dependency |
| :--- | :--- | :--- | :--- |
| **Shared Core Kernel** | `openstudio.core` | Compiler-style exception hierarchy, immutable geometry & 9-point anchor math, shared bundled TrueType `FontRegistry`, structural `RenderableCanvas` protocol, copy-on-write `VersionedStateGraph`, non-blocking WebSocket `IPCBroadcaster`, and `Session` workspace coordinator. | **Forbidden** (`0` GUI imports) |
| **2D Compositor Engine** | `openstudio.canvas` | Headless RGBA layer scene graph (`ShapeLayer`, `TextLayer`, `ImageLayer`), vectorized NumPy blend modes, `DropShadow` & `ColorAdjustment` effects, relative spatial anchoring, bounds/overlap/WCAG contrast assertions, PNG/NumPy exports, and semantic state inspection. | **Forbidden** (`0` GUI imports) |
| **Document Layout Engine** | `openstudio.document` | Multi-page (`A4`, `LETTER`, `16:9`) flow & presentation engine, two-pass deterministic box-model layout solver, `Heading`, `Paragraph`, `BulletList`, `Grid`, `Table`, `Spacer`, `Divider`, zero-copy `CanvasEmbed`, vector PDF export, and `pypdfium2` raster page rendering. | **Forbidden** (`0` GUI imports) |
| **Live Desktop Viewport** | `desktop_app` | Optional read-only `PySide6` observer application listening on `ws://127.0.0.1:8765` to display live rendered previews, hierarchical layer/block trees, bounding-box metrics, and transaction diffs. | **Optional Extra** (`PySide6 >= 6.7.0`) |
| **Agent Introspection Kit** | `agent_kit` | AST + `inspect` + NumPy docstring schema generator (`canvas_api.json`, `document_api.json`), canonical golden recipes (`01`–`03`), and closed-loop exception self-repair evaluation suite. | **Forbidden** (`0` GUI imports) |

> [!IMPORTANT]
> **Strict Headless Guarantee:** Installing and running `openstudio` and `agent_kit` requires zero display server (`X11`, `Wayland`, or Windows desktop session) and zero `PySide6` installation. Human GUI tooling is strictly an optional, read-only observer tier.

---

## 2. Functional Requirements (`FR-01` – `FR-15`)

### `FR-01`: 2D Raster/Vector Canvas Initialization, Scene Management & Export

- **ID:** `FR-01`
- **Title:** 2D Raster/Vector Canvas Initialization, Scene Management & Export
- **Priority:** `P0 — Critical`
- **Modules:** `openstudio/canvas/project.py`, `openstudio/canvas/renderer.py`
- **Detailed Specification:**
  The SDK SHALL provide a `Canvas` class initialized via:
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
  ```
  `Canvas` SHALL maintain an ordered scene graph of layers composited in ascending `(z_index, insertion_order)` over an RGBA canvas initialized from hex color `background` (`#RRGGBB` or `#RRGGBBAA`). It SHALL expose deterministic CRUD and z-order management methods:
  - `get_layer(layer_id: str) -> Layer` (raising `LayerNotFoundError` if absent)
  - `update_layer(layer_id: str, **changes: Any) -> Layer`
  - `remove_layer(layer_id: str) -> None`
  - `reorder_layer(layer_id: str, z_index: int) -> Layer`
  - `render_image() -> Image.Image` (RGBA `PIL.Image.Image`)
  - `render_array() -> NDArray[np.uint8]` (`shape == (height, width, 4)`, `dtype == np.uint8`)
  - `export_png(path: str | Path) -> Path` (creating parent directories automatically if needed)
- **Acceptance Criteria:**
  1. Instantiating `Canvas(1920, 1080, background="#0F172A")` and calling `render_array()` returns a NumPy array of exact shape `(1080, 1920, 4)` and `dtype == np.uint8` filled with `(15, 23, 42, 255)`.
  2. Calling `update_layer`, `reorder_layer`, and `remove_layer` deterministically mutates the rendered pixel output and z-stack order.
  3. Requesting an unknown `layer_id` in `get_layer`, `update_layer`, `remove_layer`, or `reorder_layer` raises `LayerNotFoundError` (`OS-E004`).
  4. `export_png()` writes a valid RGBA PNG file whose reloaded pixel buffer matches `render_array()` byte-for-byte.

---

### `FR-02`: Canvas Layer Primitives (`ShapeLayer`, `TextLayer`, `ImageLayer`)

- **ID:** `FR-02`
- **Title:** Canvas Layer Primitives (`ShapeLayer`, `TextLayer`, `ImageLayer`)
- **Priority:** `P0 — Critical`
- **Modules:** `openstudio/canvas/layers.py`, `openstudio/canvas/project.py`
- **Detailed Specification:**
  `Canvas` SHALL support three strongly typed layer primitives sharing base attributes (`id: str`, `x: float`, `y: float`, `width: float`, `height: float`, `opacity: float`, `blend_mode: BlendMode`, `z_index: int`, `visible: bool`) and exposing an exact `bounds: Rect` property:
  1. **`ShapeLayer`** via `add_shape(shape_kind: str = "rect", *, x: float = 0.0, y: float = 0.0, width: float = 100.0, height: float = 100.0, fill: str | None = "#3B82F6", stroke: str | None = None, stroke_width: float = 0.0, corner_radius: float = 0.0, points: list[tuple[float, float]] | None = None, opacity: float = 1.0, blend_mode: BlendMode | str = BlendMode.NORMAL, shadow: DropShadow | None = None, adjustment: ColorAdjustment | None = None, z_index: int | None = None, id: str | None = None) -> ShapeLayer` supporting `"rect"`, `"rounded_rect"`, `"ellipse"`, `"circle"`, `"polygon"`, and `"line"`.
  2. **`TextLayer`** via `add_text(text: str, *, x: float = 0.0, y: float = 0.0, font_family: str = "sans", font_style: FontStyle | str = FontStyle.REGULAR, font_size: int = 32, color: str = "#0F172A", max_width: float | None = None, line_height: float = 1.25, text_align: str = "left", opacity: float = 1.0, blend_mode: BlendMode | str = BlendMode.NORMAL, shadow: DropShadow | None = None, z_index: int | None = None, id: str | None = None) -> TextLayer` computing deterministic intrinsic `(width, height)` immediately upon creation/mutation using `FontRegistry` metrics and greedy word-wrapping when `max_width` is set.
  3. **`ImageLayer`** via `add_image(source: Image.Image | NDArray[np.uint8] | Path | str, *, x: float = 0.0, y: float = 0.0, width: float | None = None, height: float | None = None, fit: str = "contain", corner_radius: float = 0.0, opacity: float = 1.0, blend_mode: BlendMode | str = BlendMode.NORMAL, shadow: DropShadow | None = None, adjustment: ColorAdjustment | None = None, z_index: int | None = None, id: str | None = None) -> ImageLayer` supporting `"contain"`, `"cover"`, and `"fill"` resampling modes plus rounded-corner alpha clipping.
- **Acceptance Criteria:**
  1. `ShapeLayer` accurately renders filled and stroked rectangles, rounded rectangles (`corner_radius > 0`), ellipses/circles, and arbitrary multi-vertex polygons.
  2. `TextLayer` immediately populates non-zero `layer.width` and `layer.height` matching `FontRegistry` TrueType metrics prior to any `render_image()` call, and wraps lines within `max_width` when specified.
  3. `ImageLayer` accepts file paths, `PIL.Image.Image` instances, and `NDArray[np.uint8]` tensors (`RGB` or `RGBA`), preserving aspect ratio under `fit="contain"` and cropping centered under `fit="cover"`.

---

### `FR-03`: Non-Destructive Layer Blend Modes & Visual Effects

- **ID:** `FR-03`
- **Title:** Non-Destructive Layer Blend Modes & Visual Effects
- **Priority:** `P1 — High`
- **Modules:** `openstudio/canvas/effects.py`, `openstudio/canvas/renderer.py`
- **Detailed Specification:**
  `openstudio.canvas` SHALL support vectorized, alpha-aware compositing blend modes and non-destructive per-layer effects:
  - **`BlendMode` (`StrEnum`):** `NORMAL` (`"normal"`), `MULTIPLY` (`"multiply"`), `SCREEN` (`"screen"`), and `OVERLAY` (`"overlay"`), implemented over normalized floating-point `[0.0, 1.0]` NumPy RGBA tensors combined with Porter-Duff `source-over` alpha compositing.
  - **`DropShadow` dataclass:** `DropShadow(offset_x: float = 0.0, offset_y: float = 8.0, blur_radius: float = 16.0, color: str = "#000000", opacity: float = 0.25)` rendered behind the layer's alpha silhouette using Gaussian blur without altering the layer's logical layout `Rect`.
  - **`ColorAdjustment` dataclass:** `ColorAdjustment(brightness: float = 1.0, contrast: float = 1.0, saturation: float = 1.0)` applied non-destructively to `ShapeLayer` and `ImageLayer` raster buffers during rendering.
- **Acceptance Criteria:**
  1. Compositing pure white (`#FFFFFF`) with `BlendMode.MULTIPLY` leaves underlying pixels unchanged; compositing pure black (`#000000`) with `BlendMode.SCREEN` leaves underlying pixels unchanged; `BlendMode.OVERLAY` darkens dark base pixels and brightens light base pixels according to the piecewise overlay equation.
  2. Attaching `DropShadow` produces soft alpha falloff pixels around the layer offset by `(offset_x, offset_y)` while keeping `layer.bounds` equal to the logical geometry box for clean alignment.
  3. Modifying or removing `ColorAdjustment` via `update_layer` restores original unadjusted source pixel values with zero cumulative degradation.

---

### `FR-04`: Declarative 9-Point Relative Spatial Anchoring

- **ID:** `FR-04`
- **Title:** Declarative 9-Point Relative Spatial Anchoring
- **Priority:** `P0 — Critical`
- **Modules:** `openstudio/core/geometry.py`, `openstudio/canvas/project.py`
- **Detailed Specification:**
  To eliminate blind coordinate arithmetic by AI agents, `Canvas` SHALL provide declarative alignment and directional placement operations backed by `openstudio.core.geometry`:
  - **`Anchor` (`StrEnum`):** 9 canonical points: `TOP_LEFT`, `TOP_CENTER`, `TOP_RIGHT`, `CENTER_LEFT`, `CENTER`, `CENTER_RIGHT`, `BOTTOM_LEFT`, `BOTTOM_CENTER`, `BOTTOM_RIGHT`.
  - **`align_to`:**
    ```python
    canvas.align_to(
        layer_id: str,
        target: str = "canvas",
        anchor: Anchor | str = Anchor.CENTER,
        *,
        offset_x: float = 0.0,
        offset_y: float = 0.0,
        margin: float = 0.0,
    ) -> Rect
    ```
    Aligns `layer_id` against either the full canvas (`target="canvas"`) or another layer (`target="<reference_layer_id>"`), applying inward edge `margin` on boundary anchors (`left`/`right`/`top`/`bottom`) plus explicit `(offset_x, offset_y)`.
  - **Directional Placement Methods:**
    - `place_below(layer_id: str, reference_id: str, *, gap: float = 16.0, align: str = "left") -> Rect`
    - `place_above(layer_id: str, reference_id: str, *, gap: float = 16.0, align: str = "left") -> Rect`
    - `place_right_of(layer_id: str, reference_id: str, *, gap: float = 16.0, align: str = "top") -> Rect`
    - `place_left_of(layer_id: str, reference_id: str, *, gap: float = 16.0, align: str = "top") -> Rect`
    Each method positions `layer_id` outside `reference_id` separated by `gap` pixels along the primary axis and aligned along the cross-axis (`"left" | "center" | "right"` for vertical placement; `"top" | "center" | "bottom"` for horizontal placement), returning the updated `Rect`.
- **Acceptance Criteria:**
  1. `align_to(id, "canvas", Anchor.TOP_LEFT, margin=40)` places the layer at `(40.0, 40.0)`; `Anchor.BOTTOM_RIGHT` with `margin=40` places it at `(W - w - 40.0, H - h - 40.0)`; `Anchor.CENTER` places its center exactly at `(W / 2, H / 2)`.
  2. `place_below(b, a, gap=24, align="center")` sets `b.y == a.bounds.bottom + 24` and `b.bounds.center_x == a.bounds.center_x`.
  3. Chaining `align_to` and `place_*` across 5+ dependent layers produces zero overlap among sequentially placed siblings.

---

### `FR-05`: Programmatic Canvas Spatial & WCAG Accessibility Assertions

- **ID:** `FR-05`
- **Title:** Programmatic Canvas Spatial & WCAG Accessibility Assertions
- **Priority:** `P0 — Critical`
- **Modules:** `openstudio/canvas/project.py`, `openstudio/core/errors.py`
- **Detailed Specification:**
  `Canvas` SHALL expose three deterministic verification methods callable directly or automatically on transaction commit:
  1. **`assert_within_bounds(padding: float = 0.0) -> None`:** Verifies every visible layer's `Rect` lies completely within `Rect(padding, padding, width - 2 * padding, height - 2 * padding)`. On violation, raises `SpatialBoundsError` (`OS-E001`) detailing offending `layer_id`, layer bounds, safe canvas bounds, exact pixel overflow per edge (`left`, `top`, `right`, `bottom`), and a suggested `align_to(..., margin=...)` or `max_width` fix.
  2. **`assert_no_overlaps(layer_ids: list[str] | None = None, *, only_text: bool = False) -> None`:** Checks pairwise bounding-box intersections across the specified subset (or all visible layers, filtered to `TextLayer` instances when `only_text=True`). On positive intersection area (`area > 0`), raises `LayerOverlapError` (`OS-E002`) detailing both layer IDs, their rects, the intersection `Rect`, overlap area in `px²`, and a concrete `place_below` / `place_right_of` remediation call.
  3. **`assert_contrast(layer_id: str, *, min_ratio: float = 4.5) -> float`:** Renders the background scene strictly *beneath* `layer_id` (all visible layers with lower stacking order over the canvas background), samples the effective background relative luminance inside `layer_id`'s bounding box, computes the WCAG 2.1 contrast ratio against `TextLayer.color` (or `ShapeLayer.fill`), returns the computed ratio `>= min_ratio`, or raises `ContrastError` (`OS-E003`) containing measured contrast ratio, `min_ratio`, foreground hex, sampled background hex, and high-contrast color replacement suggestions (`#FFFFFF` or `#0F172A`).
- **Acceptance Criteria:**
  1. A layer extending 18.5 px past the right edge of a 1920 px canvas triggers `SpatialBoundsError` with `details["overflow"]["right"] == 18.5`.
  2. Two overlapping `TextLayer` boxes trigger `LayerOverlapError` with exact intersection rectangle coordinates; intentional text-over-background-card layering passes when `only_text=True` is used.
  3. Light gray text (`#CBD5E1`) over a white background (`#FFFFFF`) triggers `ContrastError` (`ratio < 4.5`), whereas `#0F172A` over `#FFFFFF` returns a ratio `> 15.0`.

---

### `FR-06`: Multi-Page Document Engine & Canonical Page Presets

- **ID:** `FR-06`
- **Title:** Multi-Page Document Engine & Canonical Page Presets
- **Priority:** `P0 — Critical`
- **Modules:** `openstudio/document/doc.py`, `openstudio/document/blocks.py`
- **Detailed Specification:**
  The SDK SHALL provide `Document` and `Page` classes initialized via:
  ```python
  Document(
      size: str | PageSize = "A4",
      margins: Padding | float = 48.0,
      *,
      title: str = "Untitled Document",
      auto_paginate: bool | None = None,
      id: str | None = None,
      session: Session | None = None,
  )
  ```
  `PageSize` SHALL support case-insensitive preset resolution in typographic points (`1 pt = 1/72 in`):
  - **`A4`:** `595.28 × 841.89 pt` (default `auto_paginate=True` when `auto_paginate is None`)
  - **`LETTER`:** `612.00 × 792.00 pt` (default `auto_paginate=True` when `auto_paginate is None`)
  - **`16:9`** (`SLIDE_16_9`): `960.00 × 540.00 pt` widescreen presentation slide (default `auto_paginate=False` when `auto_paginate is None` so overflowing a slide raises `LayoutOverflowError` rather than silently spilling onto an unintended extra slide).
  `Document.add_page(background: str = "#FFFFFF") -> Page` SHALL explicitly append a new page and direct subsequent `add_*` block calls to the newly active page. If no page exists when the first block is added, Page 1 SHALL be created automatically.
- **Acceptance Criteria:**
  1. Creating `Document("A4")`, `Document("LETTER")`, and `Document("16:9")` configures exact point dimensions and default `auto_paginate` policies (`True`, `True`, and `False` respectively).
  2. Calling `doc.add_page(background="#0F172A")` starts a distinct page with its own background fill and independent content block list.

---

### `FR-07`: Structured Document Typography, Lists & Flow Primitives

- **ID:** `FR-07`
- **Title:** Structured Document Typography, Lists & Flow Primitives
- **Priority:** `P0 — Critical`
- **Modules:** `openstudio/document/blocks.py`, `openstudio/document/doc.py`
- **Detailed Specification:**
  `Document` SHALL provide declarative block-authoring methods returning typed immutable/dataclass `Block` descriptors:
  - **`Heading`:** `add_heading(text: str, *, level: int = 1, color: str = "#0F172A", align: str = "left", space_after: float = 12.0, id: str | None = None) -> Heading` supporting levels `1..4` mapped to bold typographic scale (`H1=26pt`, `H2=20pt`, `H3=16pt`, `H4=13pt`).
  - **`Paragraph`:** `add_paragraph(text: str, *, font_size: float = 11.0, line_height: float = 1.45, color: str = "#334155", align: str = "left", space_after: float = 10.0, id: str | None = None) -> Paragraph` supporting deterministic greedy word wrapping and `"left" | "center" | "right"` alignment.
  - **`BulletList`:** `add_bullet_list(items: list[str], *, font_size: float = 11.0, color: str = "#334155", indent: float = 18.0, item_gap: float = 6.0, space_after: float = 12.0, id: str | None = None) -> BulletList` rendering bullet glyphs with hanging text indentation for multi-line list items.
  - **`Spacer`:** `add_spacer(height: float = 16.0, *, id: str | None = None) -> Spacer` advancing vertical flow cursor by `height` points.
  - **`Divider`:** `add_divider(*, thickness: float = 1.0, color: str = "#CBD5E1", space_after: float = 12.0, id: str | None = None) -> Divider` rendering a full-content-width horizontal rule.
- **Acceptance Criteria:**
  1. Multi-sentence `Paragraph` and multi-line `BulletList` items wrap cleanly within the page's printable width (`page_width - margins.horizontal`) without horizontal clipping.
  2. `Heading` levels `1..4` render with monotonically decreasing bold font sizes and exact `space_after` vertical spacing.
  3. `Spacer` and `Divider` advance subsequent blocks' `y` positions by exact deterministic point offsets verifiable via `doc.inspect_state()`.

---

### `FR-08`: Multi-Column Grids & Styled Data Tables

- **ID:** `FR-08`
- **Title:** Multi-Column Grids & Styled Data Tables
- **Priority:** `P0 — Critical`
- **Modules:** `openstudio/document/blocks.py`, `openstudio/document/layout.py`
- **Detailed Specification:**
  `Document` SHALL support two structured composite layout blocks:
  1. **`Grid`:**
     ```python
     doc.add_grid(
         blocks: list[Block],
         *,
         columns: int | list[float] = 2,
         gap: float = 16.0,
         space_after: float = 14.0,
         id: str | None = None,
     ) -> Grid
     ```
     Accepts either an integer column count (`columns=3` -> equal widths) or relative column weights (`columns=[2.0, 1.0]` -> `2/3` and `1/3` of `available_width - (k - 1) * gap`), partitioning child `blocks` into row-major cells, measuring each child within its assigned column width, and setting each grid row's height to the maximum child height in that row.
  2. **`Table`:**
     ```python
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
     ```
     Normalizes `col_widths` (equal distribution when `None`, or proportional/explicit point widths validated against printable width), wraps cell text inside `col_width - 2 * cell_padding`, renders styled header backgrounds, zebra-striped body rows, and crisp grid borders.
- **Acceptance Criteria:**
  1. A 3-column `Grid` on an `A4` page (`available_width = 499.28 pt`, `gap = 16.0 pt`) assigns each column an exact width of `(499.28 - 32.0) / 3 = 155.76 pt` and aligns sibling row tops identically.
  2. A `Table` with long cell strings wraps text onto multiple lines inside its cell, expands that row's height to fit all wrapped lines plus `2 * cell_padding`, and never overlaps adjacent columns or subsequent blocks.
  3. Passing a `Table` whose explicit `sum(col_widths)` exceeds printable page width raises `LayoutOverflowError` (`OS-E101`).

---

### `FR-09`: Two-Pass Deterministic Box-Model Layout Solver & Vector/Raster Export

- **ID:** `FR-09`
- **Title:** Two-Pass Deterministic Box-Model Layout Solver & Vector/Raster Export
- **Priority:** `P0 — Critical`
- **Modules:** `openstudio/document/layout.py`, `openstudio/document/exporter.py`
- **Detailed Specification:**
  `openstudio.document` SHALL implement a custom **Two-Pass Deterministic Box-Model Layout Solver** (`DocumentLayoutSolver`) decoupled from ReportLab's opaque `Platypus` flowables so exact bounding boxes are known prior to PDF emission:
  - **Pass 1 (`measure`):** Computes intrinsic width, wrapped text lines, row heights, and total block height in points for every `Block` using `FontRegistry` TrueType glyph advances.
  - **Pass 2 (`arrange`):** Assigns exact `(page_index, x, y, width, height)` coordinates in top-left page space. When a block exceeds remaining vertical page height:
    - If `auto_paginate=True` and the block fits on a fresh page, the solver automatically allocates a new flow page and places the block at `margins.top`.
    - If `auto_paginate=False` (e.g., `16:9` slides) or a single atomic block exceeds total printable page height (`H_avail`), `verify_layout()` / rendering raises `LayoutOverflowError` (`OS-E101`) with exact overflow delta in points.
  - **Exporters:**
    - `verify_layout() -> None`
    - `render_pdf_bytes() -> bytes` and `export_pdf(path: str | Path) -> Path` (vector text, vector lines/rects, embedded lossless raster images via `ReportLab` low-level `pdfgen.canvas.Canvas`).
    - `render_pages_images(*, dpi: int = 144) -> list[Image.Image]`
    - `render_pages_arrays(*, dpi: int = 144) -> list[NDArray[np.uint8]]`
    - `export_pages_png(output_dir: str | Path, *, prefix: str = "page", dpi: int = 144) -> list[Path]` (rasterized directly from in-memory PDF bytes via `pypdfium2`).
- **Acceptance Criteria:**
  1. Adding 40 paragraphs to an `A4` document (`auto_paginate=True`) automatically flows content across multiple pages with zero vertical overlap or bottom-margin clipping.
  2. Overflowing a `16:9` slide deck page (`auto_paginate=False`) by `34.5 pt` raises `LayoutOverflowError` (`OS-E101`) reporting `overflow_pt == 34.5`.
  3. `render_pdf_bytes()` produces valid `%PDF-` bytes with selectable vector text, and `render_pages_images(dpi=144)` renders one RGB/RGBA `PIL.Image.Image` per solved page completely in memory.

---

### `FR-10`: Zero-Copy Cross-Engine Canvas Embedding (`add_canvas_embed`)

- **ID:** `FR-10`
- **Title:** Zero-Copy Cross-Engine Canvas Embedding (`add_canvas_embed`)
- **Priority:** `P0 — Critical`
- **Modules:** `openstudio/core/protocols.py`, `openstudio/document/doc.py`, `openstudio/document/exporter.py`
- **Detailed Specification:**
  `Document` SHALL natively embed live `Canvas` compositions via:
  ```python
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
  ```
  - `canvas` SHALL be typed against the `RenderableCanvas` structural `Protocol` in `openstudio.core.protocols` (`width`, `height`, `render_image()`, `render_array()`, `inspect_state()`) so `openstudio.document` maintains zero import dependency on `openstudio.canvas`.
  - Scaling: If both `width` and `height` are omitted, the embed scales proportionally to `min(available_width, canvas.width * 0.5)` preserving aspect ratio `canvas.width / canvas.height`; if one dimension is given, the other is computed proportionally. If `width > available_width`, `LayoutOverflowError` (`OS-E101`) is raised.
  - **Zero Temporary Disk I/O:** During PDF export, `Canvas.render_image()` SHALL be passed directly in memory to ReportLab via `reportlab.lib.utils.ImageReader(pil_image)` without writing any temporary `.png` or `tempfile` artifact to the filesystem.
- **Acceptance Criteria:**
  1. Embedding a `1200 × 600` `Canvas` chart/banner into an `A4` report or `16:9` presentation deck renders crisply inside both the exported PDF and `pypdfium2`-rendered page PNGs with optional centered/aligned caption text below.
  2. Monkeypatching/auditing `tempfile` and `Path.open` confirms **zero** temporary disk files are created during `add_canvas_embed()` + `render_pdf_bytes()`.

---

### `FR-11`: Atomic Copy-on-Write Transactions & Automatic Rollback

- **ID:** `FR-11`
- **Title:** Atomic Copy-on-Write Transactions & Automatic Rollback
- **Priority:** `P0 — Critical`
- **Modules:** `openstudio/core/graph.py`, `openstudio/canvas/project.py`, `openstudio/document/doc.py`
- **Detailed Specification:**
  Both `Canvas` and `Document` SHALL back their mutable domain state with `VersionedStateGraph` (`openstudio/core/graph.py`) and expose transactional context managers:
  - `Canvas.transaction(label: str = "canvas_edit", *, validate_bounds: bool | None = None, forbid_text_overlap: bool = False)` (where `validate_bounds` defaults to `self.strict_bounds`)
  - `Document.transaction(label: str = "document_edit", *, validate_layout: bool = True)`
  Upon entering `with proj.transaction(...):`:
  1. If a transaction is already open on `proj`, `InvalidTransactionError` (`OS-E201`) SHALL be raised immediately.
  2. `VersionedStateGraph` captures a deep copy-on-write snapshot of the current committed state.
  3. All layer/block mutations execute against the candidate working state.
  4. On normal block exit, the domain validation hook runs (`assert_within_bounds` / `assert_no_overlaps(only_text=True)` for `Canvas`; `verify_layout()` for `Document`).
  5. If an exception is raised either inside the `with` body or by the exit validator, `VersionedStateGraph` atomically restores the pre-transaction snapshot, logs a `rolled_back` `TransactionRecord`, broadcasts a `state.rolled_back` IPC event (if bound to a `Session`), and re-raises the exception.
  6. If validation succeeds, `version` increments monotonically by `+1`, a `StateDiff` and `committed` `TransactionRecord` are appended, and a `state.committed` IPC event is emitted.
- **Acceptance Criteria:**
  1. Adding 3 valid layers followed by 1 out-of-bounds layer inside `with canvas.transaction():` raises `SpatialBoundsError` and leaves `canvas.inspect_state()["layers"]` completely unchanged at its pre-transaction state and version number.
  2. Attempting nested `with canvas.transaction():` blocks raises `InvalidTransactionError` (`OS-E201`) without corrupting existing state.
  3. Successful transactions increment `version` (`0 -> 1 -> 2`) and record exact `StateDiff` entries (`added`, `modified`, `removed`).

---

### `FR-12`: Structured Semantic State Inspection (`inspect_state()`)

- **ID:** `FR-12`
- **Title:** Structured Semantic State Inspection (`inspect_state()`)
- **Priority:** `P0 — Critical`
- **Modules:** `openstudio/canvas/project.py`, `openstudio/document/doc.py`, `openstudio/core/session.py`
- **Detailed Specification:**
  `Canvas`, `Document`, and `Session` SHALL each expose `inspect_state() -> dict[str, Any]` returning a pure-Python, `json.dumps()`-serializable dictionary:
  - **`Canvas.inspect_state()`:** `project_id`, `kind` (`"canvas"`), `version`, `width`, `height`, `background`, `strict_bounds`, `layer_count`, ordered `layers` list (each with `id`, `type`, `z_index`, `visible`, `opacity`, `blend_mode`, exact `bounds` `{x, y, width, height, right, bottom, center_x, center_y}`, and type-specific attributes such as `text`, `wrapped_lines`, `font_size`, `color`), plus `last_transaction`.
  - **`Document.inspect_state()`:** `project_id`, `kind` (`"document"`), `version`, `title`, `page_size` (`name`, `width_pt`, `height_pt`), `margins`, `auto_paginate`, `page_count`, `layout_valid`, and solved `pages` list (each with `page_number`, `background`, `used_height_pt`, `remaining_height_pt`, `occupancy_ratio`, and positioned `blocks` with exact `{id, type, x, y, width, height}` coordinates).
  - **`Session.inspect_state()`:** `session_id`, `ipc_endpoint`, `project_count`, and per-registered-project state summaries.
- **Acceptance Criteria:**
  1. `json.dumps(canvas.inspect_state())` and `json.dumps(doc.inspect_state())` succeed without custom encoders.
  2. Every `TextLayer` and `Block` entry in `inspect_state()` includes exact solved bounding-box coordinates enabling an AI agent to compute precise remaining whitespace and spatial relationships without visual OCR.

---

### `FR-13`: Non-Blocking WebSocket Live Viewport IPC

- **ID:** `FR-13`
- **Title:** Non-Blocking WebSocket Live Viewport IPC
- **Priority:** `P1 — High`
- **Modules:** `openstudio/core/ipc.py`, `openstudio/core/session.py`
- **Detailed Specification:**
  `openstudio.core.ipc` and `openstudio.core.session` SHALL implement a real-time local event broadcast channel over `ws://127.0.0.1:8765`:
  - `Session(host: str = "127.0.0.1", port: int = 8765, *, enable_ipc: bool = True)` registers `Canvas` and `Document` instances (either via `session.register(proj)` or `Canvas(..., session=session)` / `Document(..., session=session)`).
  - On registration, transaction commit, or transaction rollback, `Session` constructs a validated `ViewportEvent` Pydantic v2 payload containing event metadata, `inspect_state()`, `StateDiff`, and a downscaled base64 PNG preview (`preview_png_b64`), dispatching it via `IPCBroadcaster`.
  - **Strict Non-Blocking Fast-Fail:** If `enable_ipc=False` or no WebSocket viewport hub is listening on `ws://127.0.0.1:8765`, `IPCBroadcaster` MUST detect the closed port within `< 5 ms` and drop the event silently without raising exceptions, printing traceback noise, or blocking headless execution.
- **Acceptance Criteria:**
  1. When a mock or live WebSocket server listens on `ws://127.0.0.1:8765`, committing a `Canvas` or `Document` transaction delivers a valid `ViewportEvent` JSON message containing `state`, `diff`, and decodable `preview_png_b64`.
  2. When nothing is listening on port `8765`, running a `Session`-attached `Canvas` or `Document` script succeeds with zero errors and `< 5 ms` IPC probe overhead.

---

### `FR-14`: Optional Read-Only PySide6 Desktop Live Viewport

- **ID:** `FR-14`
- **Title:** Optional Read-Only PySide6 Desktop Live Viewport
- **Priority:** `P1 — High`
- **Modules:** `desktop_app/main.py`, `desktop_app/ws_client.py`
- **Detailed Specification:**
  `desktop_app` SHALL provide an optional, human-facing live observer GUI powered by `PySide6 >= 6.7.0`:
  - **`ws_client.py`:** Runs an `asyncio` WebSocket hub/listener on `ws://127.0.0.1:8765` inside a dedicated background thread (`QThread` / `QObject` worker), parsing incoming `ViewportEvent` JSON payloads and emitting thread-safe Qt signals to the UI thread.
  - **`main.py`:** Renders a clean 3-pane read-only workspace:
    1. **Project & Scene Tree Inspector (Left Pane):** Lists active registered `Canvas` and `Document` projects, hierarchical layers/pages/blocks, and exact bounding-box coordinates.
    2. **Live Rendered Viewport (Center Pane):** Displays the decoded high-clarity PNG preview (`QPixmap`) with smooth fit-to-window / zoom scaling and page selector for multi-page documents.
    3. **Transaction & Diff Feed (Right/Bottom Pane):** Streams chronological `state.committed` and `state.rolled_back` records, transaction labels, version numbers, render latencies, and `StateDiff` summaries.
  - Strictly **read-only**: the UI exposes zero drag-and-drop or property-editing controls so Python scripts remain the single source of truth.
- **Acceptance Criteria:**
  1. `desktop_app` imports cleanly when `PySide6` is installed and instantiates its `MainWindow` and WebSocket worker cleanly under `QT_QPA_PLATFORM=offscreen` in automated tests.
  2. Feeding a `ViewportEvent` payload into the viewport updates the active project list, scene tree nodes, preview `QPixmap`, and transaction diff log without blocking the Qt event loop.

---

### `FR-15`: Automated NumPy-Docstring JSON Schema Introspection & Agent Kit

- **ID:** `FR-15`
- **Title:** Automated NumPy-Docstring JSON Schema Introspection & Agent Kit
- **Priority:** `P0 — Critical`
- **Modules:** `agent_kit/generate_schemas.py`, `agent_kit/schemas/*.json`, `agent_kit/recipes/*.py`, `agent_kit/evals/test_self_repair.py`
- **Detailed Specification:**
  `agent_kit` SHALL equip LLM coding agents with machine-readable tool schemas, golden reference scripts, and closed-loop self-repair verification:
  1. **`agent_kit/generate_schemas.py`:** Introspects live `Canvas` and `Document` classes (plus supporting types `Anchor`, `BlendMode`, `FontStyle`, `DropShadow`, `ColorAdjustment`, `Padding`, `PageSize`, and `Block` constructors) using `inspect.signature`, `typing.get_type_hints`, and a structured NumPy docstring parser (`Summary`, `Parameters`, `Returns`, `Raises`, `Examples`), writing deterministic JSON schemas to:
     - `agent_kit/schemas/canvas_api.json`
     - `agent_kit/schemas/document_api.json`
  2. **Golden Recipes (`agent_kit/recipes/`):**
     - `01_launch_banner.py`: Multi-layer 1080p marketing banner showcasing relative anchoring, drop shadows, blend modes, and WCAG contrast verification.
     - `02_executive_report.py`: Multi-page `A4` executive brief showcasing headings, paragraphs, bullet lists, KPI grids, styled financial tables, and vector PDF + PNG export.
     - `03_cross_app_deck.py`: Widescreen `16:9` presentation deck embedding live `Canvas` data visualizations zero-copy into `Document` slides via `add_canvas_embed()`.
  3. **Self-Repair Evaluation (`agent_kit/evals/test_self_repair.py`):** Simulates faulty agent layout attempts (bounds overflow, text overlap, low contrast, slide overflow), verifies atomic transaction rollback, parses structured `OpenStudioError` `details`/`hint` payloads, applies programmatic repairs, and asserts final clean export.
- **Acceptance Criteria:**
  1. Running `python -m agent_kit.generate_schemas` exits `0` and produces valid, non-empty JSON schemas covering 100% of public `Canvas` and `Document` authoring/assertion methods with parameter types, defaults, descriptions, return types, and raised error codes.
  2. All three golden recipes execute end-to-end headlessly in `< 1 s` each, passing all spatial/layout assertions and exporting non-empty artifacts into `workspace/`.
  3. `pytest agent_kit/evals/test_self_repair.py` passes 100% of closed-loop fault-injection and programmatic self-repair scenarios.

---

## 3. Technical & Non-Functional Requirements (`NFR-01` – `NFR-10`)

### `NFR-01`: Strict Headless Isolation (Zero GUI / Display Dependencies in Core SDK)
- **Category:** Architectural Isolation & Portability
- **Specification:** No module under `openstudio/` (`openstudio.core`, `openstudio.canvas`, `openstudio.document`) or `agent_kit/` SHALL import `PySide6`, `PyQt5`, `PyQt6`, `tkinter`, `wx`, or require an active `X11`/`Wayland` `$DISPLAY` server at import time or runtime.
- **Verification Metric:** Static AST import scan across all `openstudio/**/*.py` files finds `0` references to `PySide6`; importing `openstudio` and executing `Canvas` + `Document` workflows leaves `"PySide6" not in sys.modules`.

### `NFR-02`: Cross-OS Deterministic Rendering via Shared Bundled TrueType Fonts
- **Category:** Reproducibility & Cross-Platform Determinism
- **Specification:** `FontRegistry` (`openstudio/core/fonts.py`) SHALL resolve identical bundled Bitstream Vera TrueType (`.ttf`) font binaries (`Vera.ttf`, `VeraBd.ttf`, `VeraIt.ttf`, `VeraBI.ttf`, `VeraSe.ttf`, `VeraSeBd.ttf`, `VeraMono.ttf`, `VeraMoBd.ttf`) across both `Pillow` (`ImageFont.truetype`) and `ReportLab` (`TTFont`), completely avoiding OS-dependent system font lookup (`Arial`, `Segoe UI`, `Helvetica`, `DejaVu`).
- **Verification Metric:** Identical text inputs produce identical line-wrap splits, identical `TextLayer` pixel bounding boxes, and identical `DocumentLayoutSolver` point heights across Windows, macOS, and Linux.

### `NFR-03`: Canvas 1080p Render & Assertion Latency SLA (`< 150 ms`)
- **Category:** Performance SLA
- **Specification:** Composing, validating (`assert_within_bounds`, `assert_no_overlaps`, `assert_contrast`), and rendering (`render_array()` / `render_image()`) a representative 10-layer `1920 × 1080` `Canvas` scene (including shapes, wrapped text, drop shadow, and blend modes) SHALL complete in **under `150 ms`** (warm cache, median/p95 on standard developer CPU).
- **Verification Metric:** Timed benchmark assertion in `tests/test_canvas.py` using `time.perf_counter()` verifies elapsed render duration `< 0.150` seconds.

### `NFR-04`: Document 2-Page Solve + Vector PDF + Raster PNG Latency SLA (`< 400 ms`)
- **Category:** Performance SLA
- **Specification:** Running the two-pass box-model layout solver, generating in-memory vector PDF bytes (`render_pdf_bytes()`), and rasterizing page previews at 144 DPI (`render_pages_arrays(dpi=144)`) for a representative 2-page `Document` (containing headings, paragraphs, bullet list, 2-column grid, styled table, and embedded `Canvas`) SHALL complete in **under `400 ms`** (warm font registry).
- **Verification Metric:** Timed benchmark assertion in `tests/test_document.py` / `tests/test_cross_app.py` using `time.perf_counter()` verifies end-to-end duration `< 0.400` seconds.

### `NFR-05`: Non-Blocking WebSocket IPC Latency SLA (`< 50 ms` Active, `< 5 ms` Offline)
- **Category:** Responsiveness & Fault Isolation
- **Specification:** When a `desktop_app` WebSocket listener is connected on `ws://127.0.0.1:8765`, generating the downscaled preview frame, serializing `ViewportEvent`, and dispatching over loopback WebSocket SHALL add **`< 50 ms`** per committed transaction. When no listener is active, offline fast-fail detection SHALL add **`< 5 ms`**.
- **Verification Metric:** Timed IPC tests in `tests/test_desktop_ipc.py` verify `< 0.050` s connected broadcast and `< 0.005` s offline fast-fail.

### `NFR-06`: Actionable Compiler-Style Spatial & Domain Diagnostics
- **Category:** AI Agent Ergonomics & Self-Repairability
- **Specification:** Every domain failure MUST inherit from `OpenStudioError` and populate:
  1. Unique stable error code (`OS-E001` through `OS-E201`: `OS-E001` `SpatialBoundsError`, `OS-E002` `LayerOverlapError`, `OS-E003` `ContrastError`, `OS-E004` `LayerNotFoundError`, `OS-E101` `LayoutOverflowError`, `OS-E201` `InvalidTransactionError`).
  2. Machine-readable `details: dict[str, Any]` containing exact numerical measurements (`px`, `pt`, `px²`, contrast ratios, offending IDs).
  3. Concrete `remediation: str | None` containing an executable Python method invocation (`canvas.place_below(...)`, `canvas.align_to(...)`, `canvas.update_layer(...)`, `doc.add_page()`) that resolves the violation.
- **Verification Metric:** Unit and self-repair evaluation tests parse `exc.code`, `exc.details`, `exc.remediation`, and `str(exc)` across all 6 concrete exception subclasses without regex fragility.

### `NFR-07`: Strict Static Type Safety (`mypy --strict`)
- **Category:** Static Verification & Type Soundness
- **Specification:** Every module in `openstudio/` SHALL begin with `from __future__ import annotations`, provide full type annotations (using Python 3.11+ syntax, `NDArray[np.uint8]`, `StrEnum`, generics, and `@runtime_checkable` `Protocol`), and pass `mypy --strict openstudio` (`warn_unreachable = true`) with zero errors. `ignore_missing_imports = true` is permitted solely for untyped third-party libraries `reportlab.*` and `pypdfium2.*`.
- **Verification Metric:** `.\.venv\Scripts\mypy.exe --strict openstudio` exits with return code `0`.

### `NFR-08`: 100% NumPy-Style Docstring Compliance
- **Category:** Documentation & Schema Introspection Integrity
- **Specification:** 100% of public modules, classes, dataclasses, enums, protocols, methods, and functions across `openstudio/`, `desktop_app/`, and `agent_kit/` SHALL include complete **NumPy-convention docstrings** (`Summary`, `Parameters`, `Returns`, `Raises`, `Examples` where applicable) so `ruff` pydocstyle (`D` rules) and `agent_kit/generate_schemas.py` operate losslessly.
- **Verification Metric:** `.\.venv\Scripts\ruff.exe check .` with `[tool.ruff.lint.pydocstyle] convention = "numpy"` reports `0` docstring violations.

### `NFR-09`: Automated Linting & Code Formatting (`ruff` 100-Char Standard)
- **Category:** Code Hygiene & Consistency
- **Specification:** All Python files across `openstudio/`, `desktop_app/`, `agent_kit/`, and `tests/` SHALL conform to `line-length = 100`, `target-version = "py311"`, and Ruff lint rules `["E", "F", "I", "UP", "B", "SIM", "D"]`.
- **Verification Metric:** Both `.\.venv\Scripts\ruff.exe check .` and `.\.venv\Scripts\ruff.exe format --check .` exit with return code `0`.

### `NFR-10`: SOLID Acyclic Modularity & Zero Temporary Filesystem Pollution
- **Category:** Software Architecture & Cleanliness
- **Specification:** Package dependencies MUST form a strict Directed Acyclic Graph (`openstudio.core` <- `openstudio.canvas` | `openstudio.document` <- `desktop_app` | `agent_kit`). `openstudio.canvas` and `openstudio.document` MUST NOT import one another directly (communicating solely via `openstudio.core.protocols.RenderableCanvas`). In-memory rendering and cross-engine embedding MUST NOT write temporary files to disk.
- **Verification Metric:** Import graph audit in `tests/test_headless_isolation.py` and zero-temp-I/O audit in `tests/test_cross_app.py` pass with zero violations.

---

## 4. Verification Traceability Matrix

| Req ID | Requirement Summary | Primary Implementation Module(s) | Verification Test Module / CLI Gate |
| :--- | :--- | :--- | :--- |
| **`FR-01`** | Canvas initialization, layer CRUD, z-ordering, PNG/array export | `openstudio/canvas/project.py`, `renderer.py` | `tests/test_canvas.py` |
| **`FR-02`** | `ShapeLayer`, `TextLayer` (wrapped TTF metrics), `ImageLayer` | `openstudio/canvas/layers.py`, `core/fonts.py` | `tests/test_canvas.py` |
| **`FR-03`** | Vectorized RGBA `BlendMode`, `DropShadow`, `ColorAdjustment` | `openstudio/canvas/effects.py`, `renderer.py` | `tests/test_canvas.py` |
| **`FR-04`** | 9-point `Anchor` `align_to` & `place_{below,above,right_of,left_of}` | `openstudio/core/geometry.py`, `canvas/project.py` | `tests/test_core_geometry.py`, `tests/test_canvas.py` |
| **`FR-05`** | `assert_within_bounds`, `assert_no_overlaps`, WCAG `assert_contrast` | `openstudio/canvas/project.py`, `core/errors.py` | `tests/test_canvas.py`, `agent_kit/evals/test_self_repair.py` |
| **`FR-06`** | `Document` & `Page` engine with `A4`, `LETTER`, `16:9` presets | `openstudio/document/doc.py`, `blocks.py` | `tests/test_document.py` |
| **`FR-07`** | `Heading`, `Paragraph`, `BulletList`, `Spacer`, `Divider` flow blocks | `openstudio/document/blocks.py`, `layout.py` | `tests/test_document.py` |
| **`FR-08`** | Multi-column `Grid` & wrapped styled `Table` layout | `openstudio/document/blocks.py`, `layout.py` | `tests/test_document.py` |
| **`FR-09`** | Two-pass box-model layout solver, `ReportLab` PDF & `pypdfium2` PNG | `openstudio/document/layout.py`, `exporter.py` | `tests/test_document.py` |
| **`FR-10`** | Zero-copy `doc.add_canvas_embed(canvas)` via `RenderableCanvas` | `openstudio/core/protocols.py`, `document/exporter.py` | `tests/test_cross_app.py` |
| **`FR-11`** | Atomic copy-on-write `with proj.transaction():` & automatic rollback | `openstudio/core/graph.py`, `canvas/project.py`, `document/doc.py` | `tests/test_core_transactions.py`, `agent_kit/evals/test_self_repair.py` |
| **`FR-12`** | JSON-serializable `inspect_state()` across `Canvas`, `Document`, `Session` | `openstudio/canvas/project.py`, `document/doc.py`, `core/session.py` | `tests/test_canvas.py`, `tests/test_document.py`, `tests/test_core_transactions.py` |
| **`FR-13`** | Non-blocking WebSocket `ViewportEvent` & `IPCBroadcaster` (`:8765`) | `openstudio/core/ipc.py`, `core/session.py` | `tests/test_desktop_ipc.py` |
| **`FR-14`** | Optional read-only `PySide6` live viewport (`desktop_app`) | `desktop_app/main.py`, `desktop_app/ws_client.py` | `tests/test_desktop_ipc.py` |
| **`FR-15`** | NumPy-docstring JSON schema generator, golden recipes, self-repair eval | `agent_kit/generate_schemas.py`, `recipes/*.py`, `evals/test_self_repair.py` | `agent_kit/evals/test_self_repair.py`, `python -m agent_kit.generate_schemas` |
| **`NFR-01`** | Zero `PySide6`/GUI imports inside `openstudio` & `agent_kit` | `openstudio/**/*`, `agent_kit/**/*` | `tests/test_headless_isolation.py` |
| **`NFR-02`** | Cross-OS deterministic bundled Bitstream Vera `.ttf` font metrics | `openstudio/core/fonts.py` | `tests/test_core_geometry.py`, `tests/test_document.py` |
| **`NFR-03`** | 1080p multi-layer `Canvas` render latency `< 150 ms` | `openstudio/canvas/renderer.py` | `tests/test_canvas.py` |
| **`NFR-04`** | 2-page `Document` solve + PDF + 144 DPI PNG latency `< 400 ms` | `openstudio/document/layout.py`, `exporter.py` | `tests/test_document.py`, `tests/test_cross_app.py` |
| **`NFR-05`** | WebSocket IPC `< 50 ms` connected / `< 5 ms` offline fast-fail | `openstudio/core/ipc.py` | `tests/test_desktop_ipc.py` |
| **`NFR-06`** | Compiler-style errors (`OS-E001`..`OS-E201`) with deltas & fix hints | `openstudio/core/errors.py` | `tests/test_core_transactions.py`, `agent_kit/evals/test_self_repair.py` |
| **`NFR-07`** | Strict static typing compliance (`mypy --strict openstudio`) | `openstudio/**/*.py`, `pyproject.toml` | `.\.venv\Scripts\mypy.exe --strict openstudio` |
| **`NFR-08`** | 100% NumPy-convention docstrings across all modules | `openstudio/`, `desktop_app/`, `agent_kit/` | `.\.venv\Scripts\ruff.exe check .` (`D` rules) |
| **`NFR-09`** | Ruff lint & 100-char formatting compliance | All repository `.py` files | `.\.venv\Scripts\ruff.exe check .` & `ruff format --check .` |
| **`NFR-10`** | SOLID acyclic dependency graph & zero temporary disk I/O | `openstudio/core/protocols.py`, all packages | `tests/test_headless_isolation.py`, `tests/test_cross_app.py` |


---

## 6. v1.0.0 Implemented Requirements Addendum (Phases 6–26)

All baseline requirements (`FR-01`–`FR-15`, `NFR-01`–`NFR-10`) are implemented and verified. Phases 6–26 delivered the following additional v1.0.0 capabilities:

- **`FR-16` Time-Travel & Serialization:** `.undo()`, `.redo()`, `.history()`, `.diff_versions()`, and deterministic `.osproj` save/load on `Canvas`, `Document`, and `Timeline`.
- **`FR-17` Pro Vector & Pure-Math Drawing:** `VectorPath` booleans/splines/arcs/offset, `ConicGradient`, `PatternFill`, `TextOnPathLayer` (PNG + SVG), and AST-whitelisted `SafeMathExpr` procedural drawing (`add_parametric_curve`, `add_polar_curve`, `add_implicit_contour`, `add_lsystem`, `add_voronoi`).
- **`FR-18` Photoshop & Canva Compositing:** Non-destructive `AdjustmentLayer` (Curves, Levels, HSL, GradientMap, global or clipped), all 16 `BlendMode`s, `LayerStyle`, `ClippingMask` (`clip_to`), `SmartPalette.from_seed()`, `add_collage_grid()`, `FlexContainer`, `RichTextLayer`, `GroupLayer`, `fit_text_to_box()`, and `auto_contrast_pill`.
- **`FR-19` Publishing, Word & Preflight QA:** Bidirectional `.docx` export/import (`export_docx` / `Document.from_docx`), `Document.from_markdown()`, cross-page paragraph/list/table splitting, orphan prevention, auto-ToC, `Chart`, `Callout`, `MetricStrip`, `Footnote`, hyperlinks, `fill_slots()`, and `preflight_audit()`.
- **`FR-20` Motion Graphics & Video (`openstudio.Timeline`):** Keyframed tracks, `Camera2D`, kinetic `Caption` + `.srt`, sequential choreography, PCM `AudioTrack`/`AudioClip` muxed into H.264+AAC `.mp4`, `AnimatedCounterClip`/`AnimatedChartClip`, `render_frames_parallel()`, and `OS-E301`/`OS-E302` timing assertions.
- **`FR-21` Native MCP Server, Security Sandbox & Bidirectional Studio:** Stdio MCP server guarded by `SafeScriptExecutor` (`OS-E601`), unified `openstudio` CLI (`init-mcp`, `doctor`, `run`, `schemas`, `mcp`, `viewport`), `openstudio.core.accel` Rust/NumPy acceleration (`atol=1`), `RenderCache`, custom fonts + `OS-E005` glyph verification, bidirectional `desktop_app` Studio Workstation with Python code emission, 7 golden recipes, and 24-task LLM benchmark harness (`24/24` offline oracle pass).
